# Dark Factory v2 · Autoresearch Lights-Out Software Factory Showcase

> **🏠 Executive Roadshow Landing Portal (路演级总览首页)**: https://chengtang1205.github.io/dark-factory-showcase/
>
> **Direct Links:**
> - **🛡️ Live Local Privacy Tool (`AI Privacy Guard`, Zero-Upload + Reversible LLM Restore)**: https://chengtang1205.github.io/dark-factory-showcase/redact.html
> - **🐍 Single-File Zero-Dependency Python CLI (`pii_guard_standalone.py`)**: https://chengtang1205.github.io/dark-factory-showcase/pii_guard_standalone.py
> - **Demo 1 · Deterministic Code Speedup (`markdown-it-py`)**: https://chengtang1205.github.io/dark-factory-showcase/markdown-it.html
> - **Demo 2 · Pure-Lexical RAG Research (`BEIR FiQA-2018`, 0-Dep CPU)**: https://chengtang1205.github.io/dark-factory-showcase/rag-fiqa.html
> - **Demo 3 · Hybrid Neural+Lexical RAG (`BEIR FiQA-2018`, 33M beats 335M)**: https://chengtang1205.github.io/dark-factory-showcase/hybrid-rag-fiqa.html
> - **Demo 4 · AI Privacy Guard Benchmark (`PII Redactor` vs Microsoft Presidio)**: https://chengtang1205.github.io/dark-factory-showcase/pii-redactor.html
> - **Demo 5 · Daily Signal Filter (`ACL WCEP-10` News Deduplicator vs `scikit-learn` / `MinHash LSH`)**: https://chengtang1205.github.io/dark-factory-showcase/news-dedup.html
> - **📰 Live Today's Morning Brief Sample (16 Finance/AI/CN RSS Feeds, 0 Token)**: https://chengtang1205.github.io/dark-factory-showcase/brief-sample.html

Powered by **Google Antigravity** + our Python **Dark Factory v2** orchestration shell (isolated `git worktree`, SHA-256 immutable harness, multi-metric Pareto guardrails, physically sealed Blind Holdout generalization gate, independent read-only cross-tier audit, and Stage-3 skill distillation).

## Live Showcase Portfolio

| Demo | Domain & Track | Dev Climb | Sealed Blind Holdout / Official Guardrail | Peer Standing & Governance Highlight |
| :--- | :--- | :--- | :--- | :--- |
| **[Demo 1: `markdown-it-py`](https://chengtang1205.github.io/dark-factory-showcase/markdown-it.html)** | Real upstream CommonMark parser (v4.3.0) | `3,192.7 → 5,392.3 KB/s` (**`+68.89%`** across 6 Keeps) | **1,189 / 1,189** official upstream tests + 1,600 adversarial fuzz parses (0 diffs) | **#1 Pure-Python** (`8,271.7 KB/s` on `spec.md`, **+26.2% faster than `mistune v3`**) · Reviewer `APPROVED` |
| **[Demo 2: `BEIR FiQA` Lexical RAG](https://chengtang1205.github.io/dark-factory-showcase/rag-fiqa.html)** | Pure CPU lexical IR (57,638 financial docs, 0 deps) | Dev `0.1779 → 0.2895` (**`+62.69%`** across 4 Keeps) | **🔒 Sealed 648-Query Test**: `0.1637 → 0.2642` (**`+61.34%`**, 0 overfitting, P95 `36.8ms`) | **#1 Pure-Python Lexical** — beats `bm25s` (`0.2514`), BEIR ES BM25 (`0.2360`), `rank-bm25` (`0.2175`), and dense `DPR` (`0.1980`) · Reviewer `APPROVED` |
| **[Demo 3: `BEIR FiQA` Hybrid RAG](https://chengtang1205.github.io/dark-factory-showcase/hybrid-rag-fiqa.html)** | 33M `bge-small-en-v1.5` + BM25+ / CSLS / PRF / k-NN PPR Graph | Dev `0.3981 → 0.4302` (**`+8.06%`** across 4 Keeps) | **🔒 Sealed 648-Query Test**: Peak **`0.4190`** (Iter 3, `+7.09%`, `8.96ms`) / Final `0.4161` (`+6.34%`) | **33M beats 10×-larger 335M `e5-large-v2` (`0.4114`)** — Blind Holdout + Independent Reviewer flagged Iter 4's mild Dev over-tuning (`APPROVED`, `risk: medium`) |
| **[Demo 4: AI Privacy Guard](https://chengtang1205.github.io/dark-factory-showcase/pii-redactor.html)** | Everyday LLM Privacy Scrubber (`ai4privacy/pii-masking-200k`, 9 PII classes, 0 deps) | Dev `0.8640 → 0.9871` (**`+14.24%`** across 2 Keeps) | **🔒 Sealed 923-Doc Test**: `0.8468 → 0.9794` (**`+15.67%`**, Exact `0.9794`, 12/12 Adversarial, P95 `0.11ms`) | **#1 Overall — Beats Microsoft Presidio (`0.9269`, 6/12 Adv) by +5.25 pts & 77× faster** · Reviewer caught `1.62s` ReDoS before ship → hardened to `0.63ms` & packaged into **[redact.html](https://chengtang1205.github.io/dark-factory-showcase/redact.html)** |
| **[Demo 5: Daily Signal Filter](https://chengtang1205.github.io/dark-factory-showcase/news-dedup.html)** | Multi-source News/RSS Event Deduplicator (`ACL 2020 WCEP-10`, EN+ZH, 0 deps) | Dev `0.7351 → 0.9342` (**`+27.08%`** across 4 Keeps) | **🔒 Sealed 1,086-Doc Test**: Peak **`0.9290`** (Iter 3, `+28.04%`, `91.1%` Singletons) / Final `0.9274` (`+27.82%`) | **#1 Overall — 0-dep Pure Python beats `scikit-learn` TF-IDF+HAC (`0.9249`), `DBSCAN` (`0.9199`), `RapidFuzz` (`0.7871`) & `datasketch MinHash LSH` (`0.6642`)** · Reviewer `APPROVED` · Live brief: **[brief-sample.html](https://chengtang1205.github.io/dark-factory-showcase/brief-sample.html)** |
