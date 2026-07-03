# calibre-nhentai-metadata

Calibre 元数据源插件：从 [nhentai.net](https://nhentai.net) 官方 API v2 下载元数据与封面。

架构与设置项参考 [Ehentai_metadata](https://github.com/nonpricklycactus/Ehentai_metadata) 。

## 安装

1. 下载最新 Release 的 zip 文件。
2. Calibre → 首选项 → 插件 → 从文件加载插件 → 选择 zip
3. 重启 Calibre

## 配置

| 设置项 | 说明 |
|--------|------|
| **nhentai API Key** | 在 [账户 API Keys](https://nhentai.net/user/settings#apikeys) 生成，必填 |
| **标签翻译为中文** | 从 GitHub EhTagTranslation 拉取翻译，本地缓存 24h |
| **移除女性标签前缀** | 中译后去掉 tags 中的 `女性:` 前缀（需开启标签翻译） |
| **使用代理 / 代理 URL** | 直连有问题时可能需要 |
| **搜索删除词** | 搜索前删除指定文本，英文逗号分隔，如 `黑白版,全彩版` |

## 使用

- **搜索**：在 Calibre 下载元数据时选择来源「nhentai Galleries」，按书名搜索
- **精确**：题名字段粘贴 `https://nhentai.net/g/{id}/`，或已有 `nhentai` identifier
- **搜索合并**：API 一次取 25 条搜索结果，从中筛前 3 个标题匹配合并 tags；主记录语言优先级：中文 → 日语 → 其他
- **书名更新**：仅当英文搜索且命中含**中文或日语** language 的图库时，用对应图库 API `pretty` 更新书名；否则**不修改** Calibre 书名

## 字段映射

| nhentai | Calibre |
|---------|---------|
| `artist` tag | 作者（**不进 tags**） |
| `group` tag | 出版方/社团（**不进 tags**；无社团时不写）；**无 artist 仅有 group 时，group 写入作者** |
| 无 artist/group | **保留 Calibre 原作者**；原书也无作者时才为 `Unknown` |
| 唯一非 `original` 的 `parody` | 丛书 series（**不进 tags**） |
| 其余 tag | tags（搜索时为前 3 条匹配合并；**不含 language**） |
| — | 不写入评分、语言 |

## 参考项目

- [nonpricklycactus/Ehentai_metadata](https://github.com/nonpricklycactus/Ehentai_metadata) — 插件结构、代理、EhTag 中译与缓存

## 许可

GPL v3（见 LICENSE）
