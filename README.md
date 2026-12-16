# 还名 · Huanming

《还名》是一款中式山海经魂类动作角色扮演游戏（ARPG）：以冷峻、荒败、去脸谱化的方式重构中国古典神话、志怪小说与地方传说。主角是无名小人物，力量来自神话遗物而非血统；叙事通过道具、残碑与 NPC 的只言片语碎片化展开。

本仓库收录《还名》目前已落地的**设定摘要、归名龛参数化 3D 模型源码、Blender 写实/卡通渲染脚本与生图自动美化管线**。

> 说明：`.glb` / `.blend` / `.png` / `.svg` 等大型二进制产物未入库（见 `.gitignore`），可按下方管线从 `.sculta` 与 Python 脚本一键复现。

## 仓库结构

```text
.
├── README.md
├── Sculta-建模插件接入说明.md        # 建模/渲染/自动美化完整说明与命令
├── sculta-mcp配置.json                # Sculta MCP 服务器配置
├── docs/
│   └── 还名-项目简介.md               # 项目定位、叙事、系统与已落地资产
└── 模型/归名龛/
    ├── 归名龛.sculta                  # 62 零件参数化模型源码（单位米，Z 向上，正面 -Y）
    ├── render_shrine.py               # Cycles 写实场景 + 渲染（内含自动美化步骤）
    ├── toon_shrine.py                 # EEVEE 原神风三阶卡通 + 反向外壳描边（内含自动美化）
    └── auto_beautify.py               # 生图自动美化后处理（零外装依赖，numpy FFT）
```

## 归名龛模型

- 总高约 3.45 m，底台对角约 3.1 m；62 个命名零件、20 种材质。
- 八角三层石台、正面三级石阶与垂带石、1.25×0.95×1.58 m 石砌龛身、前廊朱漆木柱、额枋、檐下斗拱（青绿彩画配朱红）、十字镂空石灯。
- 凹曲面攒尖瓦顶、四面瓦垄、四条垂脊与上翘檐角、正脊吻兽与铜宝珠、檐角挂链风铃。
- 门额旧金实体笔画「归名」、龛内青铜三足双耳鼎、余烬与多层自发光「名火」、苔藓与碎石。

模型源码见 [`模型/归名龛/归名龛.sculta`](模型/归名龛/归名龛.sculta)，完整规格与限制见 [`Sculta-建模插件接入说明.md`](Sculta-建模插件接入说明.md)。

## 复现管线

需本机安装 Node.js、[Sculta](https://www.npmjs.com/package/sculta-3d)（`npx -y sculta-3d` 自动获取）与 Blender 4.5 LTS。

```bash
cd 模型/归名龛

# 1) 求值参数化模型，导出 GLB、四视图预览与三视图 SVG
npx -y sculta-3d eval --strict --scene --size 1200 \
  --out "归名龛.glb" --render "归名龛-预览.png" --draw "归名龛-三视图.svg" \
  "归名龛.sculta"

# 2) 导出可编辑 .blend（Blender 不在 /Applications 时用 BLENDER_BIN 指定可执行文件）
BLENDER_BIN="$HOME/Applications/Blender.app/Contents/MacOS/Blender" \
BLENDER_TIMEOUT_SECS=120 \
npx -y sculta-3d eval --strict --scene --out "归名龛.blend" "归名龛.sculta"

# 3) 写实渲染 / 卡通描边渲染（渲染后自动美化）
BL="$HOME/Applications/Blender.app/Contents/MacOS/Blender"
"$BL" -b "归名龛.blend" -P render_shrine.py       # Cycles 写实，1500×1125
SHRINE_CLOSE=1 "$BL" -b "归名龛.blend" -P render_shrine.py   # 写实特写，1200×1500
"$BL" -b "归名龛.blend" -P toon_shrine.py         # 原神风卡通，1500×1125
TOON_CLOSE=1 "$BL" -b "归名龛.blend" -P toon_shrine.py      # 卡通特写，1200×1500

# 4) 单独对任意成片执行自动美化（默认输出 名称-美化版.png）
"$BL" -b -P auto_beautify.py -- --style auto "输入.png" "输出.png"
```

- 自动美化默认开启；环境变量 `AUTO_BEAUTIFY=0` 可跳过，`--strength 0.5` 可整体减半。
- 卡通渲染依赖 EEVEE 的 Shader to RGB 节点，不可切到 Cycles；反之写实方案使用 Cycles Metal GPU。
- `auto_beautify.py` 使用 Blender 自带的 Python + numpy，无需额外安装图像库。

## 相关仓库

- [game-forge-skill](https://github.com/caterse32/game-forge-skill) — 单文件 HTML5 游戏生成技能（《还名》系统灰盒即由同类思路验证）
