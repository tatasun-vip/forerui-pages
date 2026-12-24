# 推广核查任务执行记录

## 2026-12-01（北京时间 01:58 触发，实际跨到 16:xx 执行）

- A 手动帖 2127306699333579166：likes/retweets/replies 全 0，views=null，与 15:42 基线一致。
- D GitHub workflow agent8-x-promoter： Nov 30 的 13:00Z/15:00Z（北京 21:00/23:00）无运行记录；Dec 1 有 3 次 schedule 成功（03:36Z/05:34Z/07:33Z），日志显示均已排程到 Buffer。按任务要求 POST dispatch（seed=1130），run 46608635109 completed success，日志「已排程到 Buffer」，未出现重复排程提示。
- E 网站 analytics_events（自 2026-11-26 北京起）：总 428 条，referrer 含 t.co = 0，无 referrer = 423（基线 395，+28），t.co 引流仍为零。临时 .mjs 已删除。
- B/C Buffer insights 未能取证：browser MCP channel 长期 not active；WebFetch 被重定向到登录页；本机 Chrome Cookie 解密未成功。未编造数字。后续需恢复 browser_id=2 或提供 Buffer token。
- 经验：shell 网络曾整体 DNS 超时约 30 分钟，后自行恢复；WebFetch 可作 fxtwitter 备用通道。
