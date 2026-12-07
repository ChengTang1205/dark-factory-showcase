# Cloudflare Pages + 准点 Cron Worker 部署说明

采用 **Cloudflare 免费版零漂移混合架构**（避开 Cloudflare Workers 免费版 10ms CPU / 50 子请求限制，全链路免费）：
- **Cloudflare Pages**：托管纯净独立中文 PWA 早报（`brief_app/`，国内加速 + 支持手机安装 + 7 天历史归档 + RSS）
- **Cloudflare Cron Worker**（本目录）：每 30 分钟准点触发一次 GitHub Actions（`<1ms` CPU / `1` 子请求），彻底解决 GitHub Actions 原生 `schedule` 延迟数小时的问题
- **GitHub Actions 计算节点**：抓取 34 源 + Dark Factory 去重 + DeepSeek 增量缓存精译 + 双端部署（Cloudflare Pages + GitHub Pages）

## 一次性配置步骤

### 1. 在 GitHub 仓库中添加 Secrets
前往 `https://github.com/ChengTang1205/dark-factory-showcase/settings/secrets/actions` 添加：
- `DEEPSEEK_API_KEY`：DeepSeek API Key（开启增量精译 + 一句话核心影响；未填时自动回退本地 CTranslate2）
- `CLOUDFLARE_API_TOKEN`：Cloudflare API Token（权限勾选 `Cloudflare Pages: Edit`）
- `CLOUDFLARE_ACCOUNT_ID`：Cloudflare 右侧栏 Account ID

### 2. 部署准点 Cron Worker（本目录）
```bash
cd cloudflare_worker
npx wrangler login
npx wrangler secret put GH_PAT   # 粘贴你已有的 GitHub Fine-Grained PAT（Actions: Read and write）
npx wrangler deploy
```
部署后访问 `https://signal-brief-cron.<你的子域>.workers.dev/health` 返回 `"ok": true` 即完成！
