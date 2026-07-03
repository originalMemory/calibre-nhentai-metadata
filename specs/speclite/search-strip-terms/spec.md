# Spec: search-strip-terms

## Why
- 书名常带版本词，如“黑白版”“全彩版”，会降低 nhentai 搜索命中率
- 需要用户可配置的搜索前删除词列表

## Scope
- 新增一个字符串配置，英文逗号分隔待删除内容
- 搜索书名时先 `strip()` 前后空白，再按配置删除这些内容，之后执行现有搜索与标题匹配
- identifier/URL 精确匹配不处理
- 不做正则、大小写规则、界面多选或语言专用规则

## Plan
- [x] 在插件 options 新增字符串配置
- [x] 解析逗号分隔配置，忽略空项与首尾空白
- [x] 搜索前清洗 `current_title`：先去前后空白，再删除配置词
- [x] 用清洗后的 query 判断中英文、调用搜索、匹配结果
- [x] README 补配置说明

## Apply Notes
- 配置名建议 `search_strip_terms`
- 删除使用普通字符串替换，按用户输入原样匹配
- 清洗后为空则回退去空白后的原书名，避免配置误删导致无法搜索

## Verify
- [x] `黑白版,全彩版` 可让搜索 query 去掉对应文本
- [x] 标题前后空白不会进入搜索 query
- [x] 配置含空项如 `黑白版, ,全彩版` 不影响搜索
- [x] nhentai identifier/URL 路径不改变

## Status
- State: done
- Archived: yes
