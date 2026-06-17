# Spec: nhentai-metadata-plugin

## Why
- 仓库 `calibre-nhentai-metadata` 为空，需 Calibre 元数据源插件
- 数据源改 nhentai 官方 API v2（非 E-Hentai HTML/API）
- 搜索/解析逻辑复用 ImageManager `tran_comic.py` + `nhentai_client.py`
- 插件骨架、设置项、网络层、标签中译与缓存参考 [Ehentai_metadata](https://github.com/nonpricklycactus/Ehentai_metadata)

## Scope
- Calibre `Source` 插件 v1.0.0：`identify` + `cover`
- 设置项：API Key、proxy、`translate_tags`、`strip_female_tag_prefix`
- 搜索：API 取 25 条，筛前 3 匹配合并 tags；主记录语言优先级 中文→日语→其他
- 字段：artist/group/series/tags 拆分；不写 rating、languages
- 网络：限速 + 网络错误重试 2 次

## Plan
- [x] 搭建插件骨架
- [x] 移植 proxy / net / translation
- [x] nhentai_client / nhentai_models
- [x] identify + cover + 中译 + 搜索合并
- [x] README

## Apply Notes
- 版本 **1.0.0**
- 作者：无 artist 有 group→group 作作者；皆无→保留 Calibre 原作者
- 书名：英文搜且命中中/日 language→pretty；否则不改（非英文搜）或 jp/pretty
- tags 不含 language / artist / group
- `tag` type 映射 EhTag female/male/mixed/other

## Verify
- [x] Calibre 加载 zip 可用
- [x] 中译、去女性前缀、一人社团、保留原作者等场景实测通过

## Status
- State: done
- Archived: yes
