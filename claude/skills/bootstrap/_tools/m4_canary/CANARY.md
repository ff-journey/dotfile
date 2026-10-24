# M4 canary —— 故意含一条坏引用，别"修"它

本文件由 `m4_real_corpus_check.py` 的**断言 0（hook 还活着吗）**使用。

## 为什么需要它（2026-10-16 第 2 轮双边评审的 over-claim D5）

真实语料闸原先只有两条断言：发现集 `== golden`、发现集对
`$CLAUDE_PROJECT_DIR` 不敏感。而当前 golden 是 **0 条**。后果是：

> 若有人把 `doc_ref_integrity._is_checkable` 改成永远 `return None`
> （即 hook 完全失效），断言 1（`0 == 0`）与断言 2（四个 root 全为空、
> 完全一致）**双双 ALL PASS**。

也就是那个闸**无法区分"hook 正常"与"hook 完全失效"**。评审方同时指出它
仍有牙的部分（把作用域回退成 project root 会让四个 root 分叉 → FAIL），
所以它是"对特定回退有效、对整体失效无效"。

canary 补的是"整体失效"那一半：下面这条引用**必须**被报成缺失。报不出来
就说明 hook 死了，而不是语料干净了。

## 那条坏引用（故意的）

详见 [设计说明](this-file-does-not-exist.md)。

<!--
维护纪律：
  - **不要创建上面那条链接指向的文件**，也不要把它加进任何 `.doc-ref-ignore`。
    它存在的意义就是不存在。
    （注意：本注释刻意不复述那个文件名 —— HTML 注释**不**被 `_strip_fences`
    剔除，只有 ``` / ~~~ 代码块才剔除。第一版 canary 在这里复述了一次，
    于是断言 0 收到 2 条发现而非 1 条。这个边界原先没有被声明。）
  - 本目录在 `CORPUS_ROOTS` 的扫描里被 `SKIP_PARTS` 跳过（`_tools`），
    只由断言 0 单独加载，所以它不会污染 golden。
  - 这里刻意用 markdown 行内链接形态而非反引号形态：链接是 M4 的 _LINK
    通道，反引号是 _TICK 通道。想同时盯两条通道的话，加第二条 canary，
    别把这条改成两用。
-->
