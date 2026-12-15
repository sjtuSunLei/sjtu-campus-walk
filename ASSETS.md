# 素材与分发边界

本项目使用闵行校区 Tiled 底图、碰撞 JSON 和八张人物精灵表（主角与七位 NPC）。所有运行时素材均位于本项目目录内，目录职责见 [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md)。

## 本次随附

| 内容 | 来源与适用条件 |
| --- | --- |
| Fusion Pixel Font，12px proportional zh-Hans | 官方2026.09.25发布包，SIL Open Font License 1.1，未修改字体。目录中保留OFL及随包上游许可证、来源和原始哈希记录 |
| 项目原创代码图形、既有 favicon | 仅覆盖项目原创图形，不覆盖地图、人物、字体、第三方参考或学校公开资料 |

字体位于 `public/assets/fonts/fusion-pixel/`，包含：

- `fusion-pixel-12px-proportional-zh_hans.otf.woff2`
- `OFL.txt`、`SOURCE.json`
- `LICENSES/ark-pixel/OFL.txt`、`LICENSES/cubic-11/OFL.txt`、`LICENSES/galmuri/LICENSE.txt`

来源：[官方仓库](https://github.com/TakWolf/fusion-pixel-font)、[固定发布版本](https://github.com/TakWolf/fusion-pixel-font/releases/tag/2026.09.25)。来源记录包含字体文件和归档的 SHA-256。字体加载失败时前端回退系统字体。

## 当前地图与人物

- `public/assets/maps/minhang-campus-v2/`：当前底图和碰撞数据，源文件为 `art-sources/tiled/minhang-campus-v2/minhang-campus-v2.tmx`。文件哈希见 `src/data/campusManifest.ts`。
- `public/assets/characters/campus-v1/`：当前运行的主角、陈师傅、小田、小雨、小孙、小布、周阿姨和王师傅精灵表，源文件在 `art-sources/characters/`。
- 小布精灵由项目内现有像素角色做受控调色衍生，保持相同的 96×128 四向帧规格；没有调用外部图像生成服务。
- 周阿姨与王师傅由项目自带的 3×4 像素角色参考图确定性裁切，经 `scripts/build_character_sheet.ps1` 统一缩放和最近邻重采样；保留原始参考图，不覆盖旧精灵。
- `public/data/npc-life.json`：角色日程和活动文字，供前后端共同读取。

`scripts/verify_rpg_assets.py` 校验当前运行资源。修改 Tiled 源稿后，应重新导出 `map.png`、`map.json` 并更新 `src/data/campusManifest.ts` 中的哈希。

软件依赖：Phaser 3.90.0（MIT）、Vite（MIT）、TypeScript（Apache-2.0）；完整安装版本以锁文件为准。项目原创代码采用根目录 MIT 许可证，但该许可证不覆盖地图、人物、字体、第三方参考和知识资料。
