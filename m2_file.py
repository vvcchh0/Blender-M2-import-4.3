from . import m2_format
from .m2_format import *
from . import blp

#from . import BSP_Tree
#from .BSP_Tree import *

#from . import Collision
#from .Collision import *

import bpy
import math
from math import *
import bmesh
import struct
import tempfile
import zlib
from mathutils import Matrix, Vector
import os

# Common animation names (animID -> subAnimID -> name), used to give actions
# readable names. Unknown IDs fall back to "Anim_<id>".
_ANIM_NAMES = {
    0: {0: "Stand", 1: "Stand", 2: "Stand"},
    1: {0: "Death"},
    4: {0: "Walk"},
    5: {0: "Run"},
    8: {0: "StandWound"},
    9: {0: "CombatWound"},
    10: {0: "CombatCritical"},
    11: {0: "ShuffleLeft"},
    12: {0: "ShuffleRight"},
    14: {0: "Stun"},
    16: {0: "AttackUnarmed", 1: "AttackUnarmed", 2: "AttackUnarmed", 3: "AttackUnarmed"},
    20: {0: "ParryUnarmed"},
    25: {0: "ReadyUnarmed"},
    30: {0: "Dodge"},
    45: {0: "SwimBackwards"},
    51: {0: "ReadySpellDirected"},
    52: {0: "ReadySpellOmni"},
    53: {0: "SpellCastDirected"},
    54: {0: "SpellCastOmni"},
    55: {0: "BattleRoar"},
    60: {0: "EmoteTalk"},
    64: {0: "EmoteTalkExclamation"},
    65: {0: "EmoteTalkQuestion"},
    74: {0: "EmoteRoar"},
    99: {0: "SleepDown"},
    100: {0: "Sleep", 1: "Sleep"},
    101: {0: "SleepUp"},
    118: {0: "SpecialUnarmed"},
    125: {0: "ChannelCastOmni"},
    137: {0: "EmoteStunNoSheathe"},
    139: {0: "SpellSleepDown"},
    180: {0: "DragonTail"},
    181: {0: "DragonStomp"},
    182: {0: "DragonSpit"},
    213: {0: "CustomSpell01"},
    214: {0: "CustomSpell02"},
    215: {0: "CustomSpell03"},
    229: {0: "FlyStand"},
    233: {0: "FlyWalk"},
    234: {0: "FlyRun", 1: "FlyRun"},
    237: {0: "FlyStandWound"},
    242: {0: "FlyWalkbackwards"},
    245: {0: "FlyAttackUnarmed"},
    254: {0: "FlyReadyUnarmed"},
    274: {0: "FlySwimBackwards"},
    280: {0: "FlyReadySpellDirected"},
    281: {0: "FlyReadySpellOmni"},
    282: {0: "FlySpellCastDirected"},
    283: {0: "FlySpellCastOmni"},
    325: {0: "FlySitGroundDown"},
    326: {0: "FlySitGround"},
    327: {0: "FlySitGroundUp"},
    353: {0: "FlyChannelCastDirected"},
    354: {0: "FlyChannelCastOmni"},
    411: {0: "FlyDragonSpit"},
    455: {0: "FlyGrab"},
    456: {0: "FlyGrabClosed"},
    457: {0: "FlyGrabThrown"},
    458: {0: "ToFly"},
    463: {0: "FlyToGround"},
    464: {0: "Settle"},
    465: {0: "FlySettle"},
    469: {0: "FlyDeathStart"},
    470: {0: "FlyDeathLoop"},
    471: {0: "FlyDeathEnd"},
}

_session_materials = {}


def _purge_unused_m2_materials():
    for m in list(bpy.data.materials):
        if m.name.startswith("M2_") and m.users == 0:
            bpy.data.materials.remove(m)


def _anim_action_name(seq):
    subs = _ANIM_NAMES.get(seq.animation_id, {})
    name = subs.get(seq.sub_animation_id) or subs.get(0) or ("Anim_%d" % seq.animation_id)
    if seq.sub_animation_id:
        name = "%s_%d" % (name, seq.sub_animation_id)
    return name


def _texture_filename(tex):
    try:
        raw = b"".join(bytes(x) for x in tex.filename)
        return raw.decode("utf-8", "replace")
    except Exception:
        return ""


def _resolve_texture_path(base_dir, filename):
    if not filename:
        return None
    norm = filename.replace("\\", "/")
    candidates = [
        os.path.normpath(os.path.join(base_dir, norm)),
        os.path.join(base_dir, os.path.basename(norm)),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def _write_png(path, w, h, rgba):
    def chunk(tag, payload):
        c = struct.pack('>I', len(payload)) + tag + payload
        return c + struct.pack('>I', zlib.crc32(tag + payload) & 0xFFFFFFFF)

    raw = b''.join(b'\x00' + rgba[(y * w) * 4:(y * w + w) * 4] for y in range(h))
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
           chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def _load_image(path, image_name):
    # Prefer a PNG next to the BLP (wow.export OBJ/glTF exports convert them).
    png = os.path.splitext(path)[0] + ".png"
    if os.path.isfile(png):
        img = bpy.data.images.load(png, check_existing=True)
        img.name = image_name
        return img
    if path.lower().endswith(".blp"):
        try:
            with open(path, "rb") as f:
                data = f.read()
            w, h, rgba = blp.decode_blp(data, 0)
            # Blender's viewport does not display custom pixels on images
            # created with bpy.data.images.new (GENERATED source).  Write the
            # decoded texture to a PNG and load it as a regular FILE image so
            # material preview / viewport shading show it correctly.
            png_path = os.path.splitext(path)[0] + ".png"
            written = False
            try:
                _write_png(png_path, w, h, rgba)
                written = True
            except OSError:
                png_path = os.path.join(
                    tempfile.gettempdir(), "m2_blp_%s.png" % image_name)
                try:
                    _write_png(png_path, w, h, rgba)
                    written = True
                except OSError:
                    pass
            if written:
                img = bpy.data.images.load(png_path, check_existing=True)
                img.name = image_name
                return img
            # Last resort: in-memory image (may not preview in the viewport).
            img = bpy.data.images.get(image_name)
            if img is None:
                img = bpy.data.images.new(image_name, width=w, height=h, alpha=True)
            else:
                img.scale(w, h)
            pixels = []
            for i in range(w * h):
                r, g, b, a = rgba[i * 4:i * 4 + 4]
                pixels.extend((r / 255.0, g / 255.0, b / 255.0, a / 255.0))
            img.pixels[:] = pixels
            img.update()
            return img
        except Exception as e:
            print("[M2] BLP decode failed for %s: %s" % (path, e))
    return None


_BLEND_SUFFIX = {1: "_clip", 2: "_blend", 3: "_add"}


def _make_material(name, img, blend_mode=0):
    mat_name = "M2_" + name
    if blend_mode:
        mat_name += _BLEND_SUFFIX.get(blend_mode, "_b%d" % blend_mode)
    if mat_name in _session_materials:
        return _session_materials[mat_name]
    mat = bpy.data.materials.get(mat_name)
    if mat is not None and mat.users > 0:
        # Do not mutate a material that is still referenced (e.g. by objects
        # from an earlier import): create a fresh one with a unique name.
        # In-place repair of stale node trees proved unreliable in Blender 4.3
        # (corrupt RNA node state), so a clean rebuild is safer.
        mat = bpy.data.materials.new(mat_name)
    else:
        if mat is not None:
            bpy.data.materials.remove(mat)
        mat = bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    # Select by node TYPE, not by name: in localized Blender installations
    # the default node is named e.g. "原理化 BSDF" instead of
    # "Principled BSDF", and a name-based lookup would create a duplicate
    # BSDF (".001") that is never wired to the material output.
    bsdf = next((n for n in mat.node_tree.nodes
                 if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    if img is not None:
        tex_node = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        if not bsdf.inputs["Base Color"].is_linked:
            mat.node_tree.links.new(tex_node.outputs["Color"],
                                    bsdf.inputs["Base Color"])
        if blend_mode and (img.depth >= 32 or img.alpha_mode != "NONE"):
            if not bsdf.inputs["Alpha"].is_linked:
                mat.node_tree.links.new(tex_node.outputs["Alpha"],
                                        bsdf.inputs["Alpha"])
        # Blender 4.3 removed the true OPAQUE/ADD blend methods: new materials
        # default to HASHED (which renders opaque while alpha is unlinked),
        # CLIP is aliased to HASHED, and additive is unavailable.  Only touch
        # blend_method for the modes that actually need transparency.
        if blend_mode == 1:
            mat.blend_method = "CLIP"
            mat.alpha_threshold = 0.5
        elif blend_mode == 2:
            mat.blend_method = "BLEND"
        elif blend_mode >= 3:
            mat.blend_method = "BLEND"  # additive approximation
    _session_materials[mat_name] = mat
    return mat


def _build_submesh_materials(m2_file, skin, base_dir, texture_files=None):
    if not base_dir:
        return {}
    result = {}
    cache = {}
    # v272: this header slot is the texture combos (texture_lookup_table).
    combos = m2_file.header.texture_lookup_table
    textures = m2_file.header.textures
    materials = m2_file.header.materials
    texture_paths = {}
    for tex_i, tex in enumerate(textures):
        fname = _texture_filename(tex)
        if not fname and texture_files and tex_i < len(texture_files):
            fname = texture_files[tex_i]
        texture_paths[tex_i] = (fname, _resolve_texture_path(base_dir, fname))
    for batch in skin.texture_units:
        sub = batch.submesh_index
        if sub in result:
            continue
        tex_idx = None
        combo = batch.texture
        if combo < len(combos) and combos[combo] < len(textures):
            tex_idx = combos[combo]
        if tex_idx is None:
            result[sub] = None
            continue
        fname, path = texture_paths[tex_idx]
        # v272 M2Material is (flags u16, blendingMode u16); the legacy parser
        # stores them as type/flags, so material.flags is the blending mode.
        blend_mode = 0
        mat_idx = batch.render_flags  # materialIndex in v272
        if 0 <= mat_idx < len(materials):
            blend_mode = getattr(materials[mat_idx], "flags", 0) or 0
        base = path or fname or ("tex_%d" % tex_idx)
        key = (base, blend_mode)
        mat = cache.get(key)
        if mat is None:
            img = None
            if path:
                img = _load_image(path, os.path.splitext(os.path.basename(path))[0])
            mat_name = os.path.splitext(os.path.basename(base))[0] or base
            mat = _make_material(mat_name, img, blend_mode)
            cache[key] = mat
        result[sub] = mat
    return result


def _create_bones(m2_file, rig):
    bones = m2_file.header.bones
    if not bones:
        return
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = rig.data.edit_bones
    created = []
    pivots = [Vector((b.pivot.x, b.pivot.y, b.pivot.z)) for b in bones]
    for i, b in enumerate(bones):
        eb = ebones.new("Bone_%d" % i)
        # M2 bones have no rest rotation: the rest frame is the identity
        # orientation at the pivot.  head/tail/roll below yields a pure
        # translation rest matrix, keeping animation quaternions (authored
        # relative to that identity frame) correct in Blender.
        eb.head = pivots[i]
        eb.tail = pivots[i] + Vector((0, 1, 0))
        eb.roll = 0.0
        created.append(eb)
    for i, b in enumerate(bones):
        if 0 <= b.parent_bone < len(created):
            created[i].parent = created[b.parent_bone]
    bpy.ops.object.mode_set(mode="OBJECT")


def _get_track_keyframes(track, kind, seq_i, seq, anim_files):
    """Return (times_ms, values) for one bone track of one sequence.

    Sequences with flag 0x20 store their keyframes inside the M2 file;
    the remaining sequences store them in external .anim files whose bytes
    are supplied via anim_files[(animID, subAnimID)].
    """
    if seq_i >= len(track.timestamps) or seq_i >= len(track.values):
        return [], []
    if seq.flags & 0x20:
        ts = track.timestamps[seq_i]
        vs = track.values[seq_i]
        if not ts or not vs:
            return [], []
        times = [int(t) for t in ts]
        if kind == "rotation":
            values = [v.to_quaternion() for v in vs]
        else:
            values = [(v.x, v.y, v.z) for v in vs]
        return times, values

    import struct
    anim_data = (anim_files or {}).get((seq.animation_id, seq.sub_animation_id))
    ts_sub = track.timestamps[seq_i]
    val_sub = track.values[seq_i]
    ts_count = getattr(ts_sub, "number", 0)
    ts_off = getattr(ts_sub, "offset", 0)
    val_count = getattr(val_sub, "number", 0)
    val_off = getattr(val_sub, "offset", 0)
    if not anim_data or not ts_count or not val_count:
        return [], []
    times = list(struct.unpack_from("<%dI" % ts_count, anim_data, ts_off))
    if kind == "rotation":
        values = []
        for i in range(val_count):
            x, y, z, w = struct.unpack_from("<hhhh", anim_data, val_off + i * 8)
            q = M2CompQuat()
            q.x, q.y, q.z, q.w = x, y, z, w
            values.append(q.to_quaternion())
    else:
        values = [struct.unpack_from("<fff", anim_data, val_off + i * 12)
                  for i in range(val_count)]
    return times, values


def _build_actions(m2_file, rig, anim_files):
    bones = m2_file.header.bones
    sequences = m2_file.header.sequences
    if not sequences or not bones:
        return
    fps = bpy.context.scene.render.fps
    rig.animation_data_create()
    for seq_i, seq in enumerate(sequences):
        action_name = _anim_action_name(seq)
        action = bpy.data.actions.new(action_name)
        has_curves = False
        for bi, bone in enumerate(bones):
            bone_name = "Bone_%d" % bi
            for kind, path_tpl, size in (
                    ("translation", 'pose.bones["%s"].location', 3),
                    ("rotation", 'pose.bones["%s"].rotation_quaternion', 4),
                    ("scale", 'pose.bones["%s"].scale', 3)):
                track = getattr(bone, kind)
                times, values = _get_track_keyframes(track, kind, seq_i, seq, anim_files)
                if not times or not values:
                    continue
                frames = [t * fps / 1000.0 for t in times]
                interp = getattr(track, "interpolation_type", 1)
                data_path = path_tpl % bone_name
                for k in range(size):
                    fc = action.fcurves.new(data_path, index=k)
                    fc.keyframe_points.add(len(times))
                    for kp, fr, v in zip(fc.keyframe_points, frames, values):
                        kp.co = (fr, v[k])
                        kp.interpolation = "CONSTANT" if interp == 0 else "LINEAR"
                    has_curves = True
        if not has_curves:
            bpy.data.actions.remove(action)
            continue
        track_nla = rig.animation_data.nla_tracks.new()
        track_nla.name = action_name
        # Keep the model in its bind pose on import; unmute a track to play.
        track_nla.mute = True
        strip = track_nla.strips.new(action_name, 0, action)
        duration = (seq.length / 1000.0) * fps
        if duration <= 0:
            duration = 1.0
        strip.frame_end = strip.frame_start + duration


def _create_submesh_object(m2_file, skin, submesh, submesh_index,
                           submesh_materials, rig, obj_name, collection=None):
    """Create one Blender mesh object from a skin submesh.

    Shared by the primary (LOD 0) and additional LOD skin imports.
    """
    mesh = bpy.data.meshes.new("Mesh_" + obj_name)
    obj = bpy.data.objects.new(obj_name, mesh)
    obj.location = (0, 0, 0)
    if collection is not None:
        collection.objects.link(obj)
    else:
        bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()

    print("    - %s triangles, from %d" % (submesh.nTriangles, submesh.StartTriangle))
    submesh_triangles = skin.triangles[submesh.StartTriangle:submesh.StartTriangle+submesh.nTriangles]

    print("    - %s indices, from %d" % (submesh.nVertices, submesh.StartVertex))
    submesh_indices = skin.indices[submesh.StartVertex:submesh.StartVertex+submesh.nVertices]

    submesh_vertices = [m2_file.header.vertices[index] for index in submesh_indices]
    verts = [vertex.pos.to_tuple() for vertex in submesh_vertices]
    faces = list(map(lambda x: x.to_tuple(offset=submesh.StartVertex), submesh_triangles))

    mesh.from_pydata(verts, [], faces)
    mesh.update(calc_edges=True)

    # Normals. MeshVertex.normal is read-only since Blender 2.8,
    # so the loaded normals are applied as custom split normals.
    if hasattr(mesh, "use_auto_smooth"):
        # Removed in Blender 4.1 (auto-smooth became a modifier).
        mesh.use_auto_smooth = True
    if hasattr(mesh, "calc_normals_split"):
        # Removed in Blender 4.1; normals_split_custom_set below works
        # without it on newer versions.
        mesh.calc_normals_split()
    loop_normals = [
        submesh_vertices[loop.vertex_index].normal
        for loop in mesh.loops
    ]
    mesh.normals_split_custom_set(loop_normals)

    uv1 = mesh.uv_layers.new(name="UVMap")
    uv_layer1 = mesh.uv_layers[0]
    for i in range(len(uv_layer1.data)):
        uv = submesh_vertices[mesh.loops[i].vertex_index].tex_coords
        uv_layer1.data[i].uv = (uv[0], 1 - uv[1])
    mesh.uv_layers.active = uv1

    bone_groups = {}
    submesh_bone_table = m2_file.header.bone_lookup_table[submesh.StartBones:submesh.StartBones+submesh.nBones]
    for bone_index in submesh_bone_table:
        bone_groups[bone_index] = []

    for vertex_index, vertex in enumerate(submesh_vertices):
        for n, table_index in enumerate(vertex.bone_indices):
            # M2 vertex bone indices are global indices into the bone array
            # (verified against wow.export's glTF export), not offsets into
            # the submesh bone lookup table.
            if table_index > 0:
                bone_groups[table_index].append(
                    (vertex_index, vertex.bone_weights[n] / 255))

    for bone_index in bone_groups.keys():
        grp = obj.vertex_groups.new(name="Bone_%d" % bone_index)
        for (v, w) in bone_groups[bone_index]:
            grp.add([v], w, 'REPLACE')

    mat = submesh_materials.get(submesh_index)
    if mat is not None:
        obj.data.materials.append(mat)

    if rig is not None:
        mod = obj.modifiers.new(name="Armature", type='ARMATURE')
        mod.object = rig
    return obj

class M2File:
    def __init__(self):
        self.header = M2Header()

    def read(self, f):
        self.header.read(f)

    def loadMaterials(self, name):
        # NOTE: this is legacy pre-2.8 material code (texture_slots,
        # diffuse_intensity, ...). It is not called by the importer and
        # has not been converted to the node-based material system.
        self.materials = {}

        images = []
        imageNames = []

        # Add ghost material
        mat = bpy.data.materials.get("WowMaterial_ghost")
        if not mat:
            mat = bpy.data.materials.new("WowMaterial_ghost")
            mat.diffuse_color = (0.2, 0.5, 1.0)
            mat.diffuse_intensity = 1.0
            mat.alpha = 0.15
            mat.transparency_method = 'Z_TRANSPARENCY'
            mat.use_transparency = True

        self.materials[0xFF] = mat

        for i in range(len(self.momt.Materials)):
            material_name = name + "_Mat_" + str(i).zfill(2)

            mat = bpy.data.materials.new(material_name)
            self.materials[i] = mat

            mat.WowMaterial.Enabled = True
            mat.WowMaterial.Shader = str(self.momt.Materials[i].Shader)
            mat.WowMaterial.BlendingMode = str(self.momt.Materials[i].BlendMode)
            mat.WowMaterial.Texture1 = self.motx.GetString(self.momt.Materials[i].Texture1Ofs)
            mat.WowMaterial.Color1 = [x / 255 for x in self.momt.Materials[i].Color1[0:3]]
            mat.WowMaterial.Flags1 = '1' if self.momt.Materials[i].TextureFlags1 & 0x80 else '0'
            mat.WowMaterial.Texture2 = self.motx.GetString(self.momt.Materials[i].Texture2Ofs)
            mat.WowMaterial.Color2 = [x / 255 for x in self.momt.Materials[i].Color2[0:3]]
            mat.WowMaterial.TerrainType = str(self.momt.Materials[i].TerrainType)
            mat.WowMaterial.Texture3 = self.motx.GetString(self.momt.Materials[i].Texture3Ofs)
            mat.WowMaterial.Color3 = [x / 255 for x in self.momt.Materials[i].Color3[0:3]]
            mat.WowMaterial.Flags3 = '0' #1' if momt.Materials[i].TextureFlags1 & 0x80 else '0'

            if self.momt.Materials[i].Flags1 & 0x4:
                mat.WowMaterial.TwoSided = True
            if self.momt.Materials[i].Flags1 & 0x8:
                mat.WowMaterial.Darkened = True
            if self.momt.Materials[i].Flags1 & 0x10:
                mat.WowMaterial.NightGlow = True

            # set texture slot and load texture

            if mat.WowMaterial.Texture1:
                tex1_slot = mat.texture_slots.create(2)
                tex1_slot.uv_layer = "UVMap"
                tex1_slot.texture_coords = 'UV'

                tex1_name = material_name + "_Tex_01"
                tex1 = bpy.data.textures.new(tex1_name, 'IMAGE')
                tex1_slot.texture = tex1

                try:
                    tex1_img_filename = os.path.splitext( mat.WowMaterial.Texture1 )[0] + file_format

                    img1_loaded = False

                    # check if image already loaded
                    for iImg in range(len(images)):
                        if(imageNames[iImg] == tex1_img_filename):
                            tex1.image = images[iImg]
                            img1_loaded = True
                            break

                    # if image is not loaded, do it
                    if(img1_loaded == False):
                        tex1_img = bpy.data.images.load(texturePath + tex1_img_filename)
                        tex1.image = tex1_img
                        images.append(tex1_img)
                        imageNames.append(tex1_img_filename)

                except:
                    pass


            # set texture slot and load texture
            if mat.WowMaterial.Texture2:
                tex2_slot = mat.texture_slots.create(1)
                tex2_slot.uv_layer = "UVMap"
                tex2_slot.texture_coords = 'UV'

                tex2_name = material_name + "_Tex_02"
                tex2 = bpy.data.textures.new(tex2_name, 'IMAGE')
                tex2_slot.texture = tex2

                try:
                    tex2_img_filename = os.path.splitext( mat.WowMaterial.Texture2 )[0] + file_format

                    img2_loaded = False

                    # check if image already loaded
                    for iImg in range(len(images)):
                        if(imageNames[iImg] == tex2_img_filename):
                            tex2.image = images[iImg]
                            img2_loaded = True
                            break

                    # if image is not loaded, do it
                    if img2_loaded == False:
                        tex2_img = bpy.data.images.load(texturePath + tex2_img_filename)
                        tex2.image = tex2_img
                        images.append(tex2_img)
                        imageNames.append(tex2_img_filename)
                except:
                    pass

            # set texture slot and load texture
            if mat.WowMaterial.Texture3:
                tex3_slot = mat.texture_slots.create(0)
                tex3_slot.uv_layer = "UVMap"
                tex3_slot.texture_coords = 'UV'

                tex3_name = material_name + "_Tex_03"
                tex3 = bpy.data.textures.new(tex3_name, 'IMAGE')
                tex3_slot.texture = tex3

                try:
                    tex3_img_filename = os.path.splitext( mat.WowMaterial.Texture2 )[0] + file_format

                    img3_loaded = False

                    # check if image already loaded
                    for iImg in range(len(images)):
                        if imageNames[iImg] == tex3_img_filename:
                            tex3.image = images[iImg]
                            img3_loaded = True
                            break

                    # if image is not loaded, do it
                    if img3_loaded == False:
                        tex3_img = bpy.data.images.load(texturePath + tex3_img_filename)
                        tex3.image = tex3_img
                        images.append(tex3_img)
                        imageNames.append(tex3_img_filename)
                except:
                    pass

    def save(self, obj):
        bpy.context.view_layer.objects.active = obj

        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.reveal()
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.object.mode_set(mode='OBJECT')

        new_obj = obj.copy()
        new_obj.data = obj.data.copy()
        bpy.context.collection.objects.link(new_obj)
        bpy.context.view_layer.objects.active = new_obj

        mesh = new_obj.data
        original_mesh = obj.data

class M2SkinFile:
    def __init__(self):
        self.skin = M2SkinProfile()

    def read(self, f):
        self.skin.read(f)

    def draw_submesh(self, m2_file, base_dir=None, anim_files=None, texture_files=None):
        """Import the primary (LOD 0) skin: meshes + armature + animations."""
        mesh_name = "model"
        armature = bpy.data.armatures.new('%s_Armature' % mesh_name)
        rig = bpy.data.objects.new(mesh_name, armature)
        rig.location = (0, 0, 0)

        bpy.context.collection.objects.link(rig)
        bpy.context.view_layer.objects.active = rig
        bpy.context.view_layer.update()

        bpy.ops.object.mode_set(mode='OBJECT')
        submesh_materials = _build_submesh_materials(
            m2_file, self.skin, base_dir, texture_files)
        for submesh_index, submesh in enumerate(self.skin.submeshes):
            _create_submesh_object(
                m2_file, self.skin, submesh, submesh_index,
                submesh_materials, rig, str(submesh_index))

        # Build the skeleton and bind the meshes to it.
        _create_bones(m2_file, rig)
        _build_actions(m2_file, rig, anim_files)

    def draw_submesh_lod(self, m2_file, rig, base_dir=None, texture_files=None,
                         lod_index=1):
        """Import an additional LOD skin (meshes only, shared armature)."""
        collection = None
        if lod_index > 0:
            name = "model_LOD%d" % lod_index
            collection = bpy.data.collections.get(name)
            if collection is None:
                collection = bpy.data.collections.new(name)
            if collection.name not in bpy.context.scene.collection.children:
                bpy.context.scene.collection.children.link(collection)
        submesh_materials = _build_submesh_materials(
            m2_file, self.skin, base_dir, texture_files)
        for submesh_index, submesh in enumerate(self.skin.submeshes):
            _create_submesh_object(
                m2_file, self.skin, submesh, submesh_index,
                submesh_materials, rig,
                "LOD%d_%d" % (lod_index, submesh_index), collection)
