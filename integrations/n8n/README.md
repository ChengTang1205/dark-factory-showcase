# 用 n8n 把新闻和论文送到 Telegram

[English setup](#english-setup)

选一个 JSON 下载。在 GitHub 打开对应文件后，点击 **Download raw file**。每份文件都是独立工作流，使用 n8n 内置节点，无需额外的 AI 服务或数据库。

| 下载 | 香港时间 | 默认筛选方式 |
| --- | --- | --- |
| [AI 新闻](ai-news.json) | 每天 08:00 | 从信号早报 AI 科技频道的前 25 条中，保留 24 小时内命中主题的报道，按信源顺序最多取 5 条。 |
| [自选股新闻](stock-watch.json) | 每 30 分钟 | 在金融、AI、中文商业和新能源车四个频道搜索最近 6 小时的标题和摘要。每个频道最多 25 条，合并后按时间倒序发送最多 6 条。 |
| [arXiv 论文](arxiv-digest.json) | 每天 15:00 | 读取 cs.AI 最近 30 小时的新论文和跨类论文。按关键词相关度选 4 篇，附原文摘要摘录和论文链接。 |

## 先预览，再启用

1. 在 n8n 新建工作流，打开右上角菜单，选择 **Import from File**。默认停用，配置里的 `deliver` 也为 `false`。
2. 在 **Choose briefing rules** 修改 JSON。保留 `deliver` 为 `false`。选中 **Compose one digest**，点击 **Execute step**，查看输出的 `text`。这一步只需访问公开 RSS。手动预览不发消息，也不更新已读记录。没有匹配结果会显示 `No new matches`。
3. 用自己的 Telegram 机器人建立一个测试聊天。在 **Send digest to Telegram** 节点选择 Telegram 凭据，用测试聊天 ID 替换 `REPLACE_WITH_CHAT_ID`。密钥只填入 n8n 的凭据管理器，避免放进 JSON、截图或公开仓库。
4. 在 **Choose briefing rules** 将 `deliver` 改为布尔值 `true`，保存并发布。核对首次定时执行的结果和接收目标后再调整收件人。停用时取消发布。

**按需调整**

- AI 新闻的 `topics` 命中任一词即可。空数组表示全部。可在 `exclude` 添加不想看到的词。
- 自选股的 `watchlist` 以股票代码为键，别名数组为值。比如 `{"AAPL":["Apple","苹果"],"9988.HK":["Alibaba","阿里巴巴"]}`。代码也参与匹配。一条新闻可以标记多家公司。关键词可能误匹配，频道只包含部分报道。
- arXiv 的 `topics` 每个词若命中标题计 3 分，只在摘要中命中计 1 分。同一论文的不同修订共用 ID。默认排除更新稿。摘要直接截取论文作者原文，保留英文。
- 三份工作流都可以调整 `hours`、`heading`、`limit`（1 到 10）及定时节点。每次执行最多发一条合并消息。未来时间、缺失日期或无效链接会被跳过。超出消息预算的条目可能延至下次执行，也可能因滚出信源而错过。

**去重与边界**

同一批按 ID 和链接去重。只有正式运行且 Telegram 返回消息 ID 后，才保留最近 500 个送达 ID。n8n 的静态数据是实验功能，预览不使用历史记录。并发运行、导入新副本或送达后保存失败都可能导致重发。一个工作流的记录由其所有收件目标共享。换到独立的订阅对象时可重新导入一份。某个信源拉取失败会停止本次执行，请在执行记录中排查。

## English setup

Download the raw [AI news](ai-news.json), [watchlist](stock-watch.json) or [arXiv](arxiv-digest.json) JSON. Each uses built-in n8n nodes, public RSS feeds and one Telegram bot. All times use **Asia/Hong_Kong**. No language model is required.

1. Open a new n8n workflow and select **Import from File**. Keep the workflow unpublished and leave `deliver` set to `false`.
2. Edit the JSON in **Choose briefing rules**. Select **Compose one digest** and use **Execute step** to inspect `text`. Manual previews ignore delivery history and never send. Empty results show `No new matches`.
3. Start a test chat with your Telegram bot. In **Send digest to Telegram**, choose a Telegram credential and replace `REPLACE_WITH_CHAT_ID` with the test chat ID. Keep the token in n8n's credential manager.
4. Set `deliver` to the boolean `true`, save and publish. Check the first scheduled execution and destination before switching chats. Unpublish to stop.

**Tuning the feeds**

- **AI news at 08:00.** Keep up to five matches from the past 24 hours in feed order. This Chinese-first RSS feed contains up to 25 stories. Any term in `topics` qualifies. Leave it empty to accept every topic. Terms in `exclude` take precedence.
- **Watchlist every 30 minutes.** Four Chinese-first feeds cover finance, technology, Chinese business and EVs. Each exposes up to 25 stories. Match ticker symbols and aliases in titles and excerpts, list every matching ticker once per story, and return the six newest matches within six hours. Edit `watchlist` to suit your companies. Short aliases may produce false positives. Coverage is partial.
- **arXiv at 15:00.** Read new and cross-listed cs.AI abstracts from the past 30 hours. Each matching topic scores three points in the title or one in the abstract alone. Keep four papers with original abstract excerpts. Revisions share a paper ID.

Adjust `hours`, `heading`, `limit` (1–10) or the schedule. Each run sends at most one combined message. Entries with invalid links, missing dates or future timestamps are skipped. Articles that exceed the message budget might appear later or age out. An RSS failure stops the run.

The workflow removes duplicate links and IDs in each batch. After Telegram returns a message ID, it retains the last 500 delivered IDs in experimental workflow static data. Overlapping executions, a new import, or a failure after delivery can cause repeats. Changing the chat does not reset history. Use separate imports for independent audiences.

[Importing workflows](https://docs.n8n.io/workflows/export-import/) · [Telegram credentials](https://docs.n8n.io/integrations/builtin/credentials/telegram/) · [Schedule trigger](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/) · [Workflow static data](https://docs.n8n.io/code/cookbook/builtin/get-workflow-static-data/)

### Rebuild and test

Edit `build.mjs` and regenerate the three standalone files from the repository root. The tests check the serialized workflow graph and run the actual embedded JavaScript against offline fixtures. Use a test chat to verify your own n8n instance and Telegram credentials separately.

```sh
node integrations/n8n/build.mjs
node --test tests/n8n.test.mjs
```
