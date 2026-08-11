from . import m2_format
from .m2_format import *

from . import m2_file
from .m2_file import *

import os
import json
import re
import bpy

class M2RelativeReader:
    """Reader that translates M2-relative offsets to physical file offsets.

    M2 files store every array offset relative to the start of the MD20
    payload.  wow.export wraps that payload with an 8 byte header
    ("MD21" + 4 byte size), so without this wrapper every seek would land
    8 bytes before the intended data.  Raw MD20 files simply use base 0.
    """
    def __init__(self, raw, base=0):
        self.raw = raw
        self.base = base
        self.pos = 0
        raw.seek(base)

    def read(self, n=-1):
        if n is None or n < 0:
            data = self.raw.read()
        else:
            data = self.raw.read(n)
        self.pos += len(data)
        return data

    def seek(self, offset, whence=0):
        if whence == 0:
            target = self.base + offset
            self.pos = offset
        elif whence == 1:
            target = self.raw.tell() + offset
            self.pos += offset
        else:
            target = self.base + offset
            self.pos = offset
        self.raw.seek(target)
        return self.pos

    def tell(self):
        return self.pos

    def close(self):
        self.raw.close()

def OpenAllSkinFiles(rootName):
    i = 0
    skin_list = []
    while True:
        skinName = rootName + str(i).zfill(2) + ".skin"
        if(os.path.isfile(skinName) == False):
            break
        skin = M2SkinFile()
        skin.read(open(skinName, 'rb'))
        skin_list.append(skin)
        i += 1

    return skin_list

def _load_manifest(root_name, base_dir):
    """Return (anim_map, texture_files) from the wow.export RAW manifest.

    anim_map maps (animID, subAnimID) -> bytes of the external .anim file.
    texture_files maps M2 texture index -> exported file name (v272 M2 files
    keep texture filenames empty; the manifest is the only source).

    The wow.export RAW export writes a .manifest.json next to the .m2 which
    lists the exported animation files; fall back to filename matching when
    no manifest is available.
    """
    anim_map = {}
    texture_files = []
    manifest = root_name + ".manifest.json"
    if os.path.isfile(manifest):
        try:
            with open(manifest, "r", encoding="utf-8") as f:
                data = json.load(f)
            for t in data.get("textures", []):
                texture_files.append(t.get("file", ""))
            for a in data.get("anims", []):
                key = (a.get("animID"), a.get("subAnimID"))
                rel = a.get("file", "")
                path = os.path.normpath(os.path.join(base_dir, rel))
                if os.path.isfile(path):
                    with open(path, "rb") as f2:
                        anim_map[key] = f2.read()
        except Exception as e:
            print("[M2] Failed to read manifest %s: %s" % (manifest, e))
    else:
        base = os.path.basename(root_name)
        try:
            for fn in os.listdir(base_dir):
                m = re.match(r"^%s(\d+)-(\d+)\.anim$" % re.escape(base), fn)
                if m:
                    with open(os.path.join(base_dir, fn), "rb") as f:
                        anim_map[(int(m.group(1)), int(m.group(2)))] = f.read()
        except OSError:
            pass
    return anim_map, texture_files

def read(filename):
    f = open(filename, "rb")

    # wow.export prepends an 8-byte wrapper ("MD21" + 4-byte size) to the raw
    # M2 data. Detect it by checking for a second M2 magic at offset 8, so raw
    # "MD20"/"MD21" files remain supported as well.
    f.seek(0)
    magic = f.read(4)
    f.seek(8)
    inner_magic = f.read(4)
    f.seek(0)
    base = 8 if (magic == b"MD21" and inner_magic == b"MD20") else 0

    skin_list = []

    # root M2
    root = M2File()
    root.read(M2RelativeReader(f, base))
    rootName = os.path.splitext(filename)[0]
    skin_list.extend(OpenAllSkinFiles(rootName))

    # load all materials in root file
    #root.LoadMaterials(bpy.path.display_name_from_filepath(rootName), os.path.dirname(filename) + "\\")

    # load all lights
    #root.LoadLights(bpy.path.display_name_from_filepath(rootName))
    #root.LoadPortals(bpy.path.display_name_from_filepath(rootName))

    # create meshes
    base_dir = os.path.dirname(filename)
    anim_files, texture_files = _load_manifest(rootName, base_dir)
    m2_file._purge_unused_m2_materials()
    m2_file._session_materials.clear()
    skin_list[0].draw_submesh(root, base_dir, anim_files, texture_files)
    # Additional LOD skins share the same armature, materials and actions.
    rig = bpy.data.objects.get("model")
    for lod_index, skin in enumerate(skin_list[1:], start=1):
        skin.draw_submesh_lod(root, rig, base_dir, texture_files, lod_index)
