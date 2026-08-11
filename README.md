# Blender_M2 导入插件（wow.export 适配版）

对 2017 年发布的 `Blender_M2-master`（作者 Miton，GPL）做的现代化修复与增强，
目标是让 Blender 4.3 直接导入 wow.export 导出的 v272 M2 模型，并带出
**材质、骨骼、动画**三件套。

## 与原版相比的主要改动

- 移除已废弃的 `bpy.utils.register_module()`，改为显式 `register_class()`；
- 目录名去掉连字符（`Blender_M2_master`），否则 Python 无法导入；
- 处理 wow.export 的 `MD21 + 长度 + MD20` 包装：所有 M2 数组偏移相对 MD20
  载荷起点换算（`M2RelativeReader`）；
- 适配 v272 头部尾部布局（cameras/ribbon/particle 只读数组头，跳过
  `blend_map_overrides`）；
- 适配 Blender 2.8+ / 4.1+ API（collection/view_layer、uv_layers、
  自定义法线、`vertex_groups.new(name=...)`）；
- 新增 BLP1/BLP2 解码（`blp.py`，DXT1/3/5、调色板、BGRA），纹理优先复用
  同目录 PNG，否则解码 BLP 后写 PNG 缓存再以 FILE 源加载（解决视口白屏）；
- 材质按 `M2Material.blendingMode` 拆分（opaque / _clip / _blend），并兼容
  中文界面节点名（按节点类型选择 BSDF）；
- 生成完整 Armature（骨骼 rest 为纯平移）、按全局骨骼索引建立顶点组；
- 导入 65 条内嵌动画 + 7 条外部 `.anim`（经 manifest 映射），生成 Blender
  Action + NLA（默认静音，导入即绑定姿态）；
- 全部 LOD skin（`xxx00~03.skin`）导入，LOD1+ 放入 `model_LODN` 集合；
- `tools/` 提供可独立运行的 skin 解析与 BLP→PNG 工具。

## 使用

1. 将 `Blender_M2_master` 目录放入 Blender 的 addons 目录（或直接使用本仓库
   根目录作为 addon 目录）；
2. 偏好设置 → 插件 → 启用 “Wow M2 format (.m2)”；
3. 文件 → 导入 → Wow M2 (.m2)，选择 wow.export RAW 导出的 `.m2`。

材质依赖同目录的 `xxx.manifest.json`（wow.export RAW 导出自带）或已转换的
`.png`；没有 PNG 时插件会自动解码 `.blp` 并生成 PNG 缓存。

## 已知限制

- 导出方向不可用（原版遗留，引用不存在的模块）；
- 仅支持 wow.export 包装格式与裸 MD20；
- 全局循环（global_sequence）轨道未特殊处理；
- 骨骼 rest 为 pivot + 单位旋转（M2 无 rest 旋转字段）。

详见 `修复技术文档.md`。
