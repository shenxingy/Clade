# 更新记录

这里记录 Clade 的重要 release。`clade-mcp` Python package 与公开 tags 使用
semantic versioning。

[English](CHANGELOG.md)

## Unreleased

### 新增

- 看板的备忘现在一次打开一段对话。你可以搜索已完成的备忘，用链接直达某一条，也能看到自己在卡片上选了什么、何时选的。
- `board/`：等你决定的事都在一个页面上。会话把问题、可选的答案和自己的建议放上去，你在页面上回答，会话从命令行或日志里的一行读到。你也可以在那里留备忘，看各个会话在做什么。目录一直留在正文旁边，手机上在正文上方。它只在本机监听，用第一次启动时生成的钥匙打开，全部内容存在一个 SQLite 文件里，界面有英文和中文。用 `board/board.sh serve` 启动；`install.sh` 不会动它。见 [board/README.md](board/README.md)。

### 变更

- `install.sh` 现在保留 `~/.claude/settings.json` 里不属于 Clade 的 hook，排在 Clade 自己的后面，并说明它们在哪些事件里。以前每次安装都会不声不响地把它们丢掉，`uninstall.sh` 也会一并删除；现在它会留下它们。Clade 自己的 hook 按它运行的脚本或 prompt 的开头来认，早期版本的也认得，所以已经退役的 hook 仍会被清掉。拿不准的就留下（`configs/other-hooks.jq`）。
- `agent-patrol.py` 对没有记录可读的后台会话，给出它的启动时间，并说明这一点。以前这一栏是空的，一个卡了几个月的会话看起来像是新的。
- 通过的测试不再因为名字而被当作失败。`ci-local.py` 曾把 `tests/a.py::test_undone[AssertionError not a failure] PASSED` 这一行当成失败的测试，于是一次只是到时间被停掉的运行被报成失败，`mainline-ci.py` 还可能去找"肇事者"。现在，pytest、unittest、Jest、node、Vitest、Playwright、TAP、go、cargo 和 dotnet 报告测试通过的行都不再算作失败。本仓库四个较长的测试 job 写明了 `timeout-minutes: 30`：它们要跑 950 到 1,290 秒，而 `ci-local.py` 在空闲主机上到 900 秒就把它们停掉。
- `ci-local.py` 现在给每个步骤的时间至少等于 workflow 自己写的 `timeout-minutes`（先看步骤的，没有再看 job 的）。以前它两个都不读，每个步骤到 900 秒就被停掉（主机负载高时最多 3,600 秒），所以在 hosted 上能跑完的测试套件在这里永远跑不完。写成 `${{ }}` 表达式的数字按没写处理；`--timeout N` 仍然直接决定上限，负载仍然只会把它调高。
- 步骤因为到时间被停掉、而输出里没有失败的测试时，不再算作失败。`ci-local.py` 称它为"未证实"：整次运行仍是 `fail`、退出码 1，JSON 里那一条写着 `time_limit_only: true`。`mainline-ci.py` 把除此之外没有任何失败的运行记为 `unproven`，退出码是单独的 5：不算绿色，不重跑，不二分，不写 blocker，不点名任何人，发布的状态是 `error` 而不是 `success`。查找过程中有一次运行这样结束，查找就到此为止，不给出肇事合并；门禁自己的 `--timeout` 到时也一样。截至 2026-12-30 在一个仓库的合并后运行中实测：一个约 23 分钟的套件，workflow 允许 60 分钟，每次都在 900-1,278 秒被停掉。还留着的 13 份红色日志里都有这一条，其中 10 份没有别的失败，一个无辜的合并被点名十一次。能认出 pytest、unittest、cargo、go、Jest、node、Vitest、Playwright、dotnet test、XCTest 和 Swift Testing 在运行中打印的失败。示例 unit 给整次查找的时间从 4 小时改为 12 小时：套件拿到足够时间后，十次运行可能超过 4 小时，而被中途停掉的查找不点名任何人。
- worker 的检查点仓库现在借用项目已有的 git 对象，不再整份复制；任务合并后，它的检查点会被删除。以前每个 worker 都留下一份完整的项目副本，而且从不清理：在一个仓库里，117 份共占 160 GiB（2026-12-30 实测）。现在 `worker-checkpoint.sh` 只写 worker 新增的内容，`fast-run` 和 `run-tasks-parallel.sh` 会删掉已合并任务的检查点。被阻塞、失败或有冲突的任务保留自己的检查点。在此之前生成的仓库不受影响，用 `du -sh .git/clade/fast-run/*/shadow` 可以看到它们占多少空间。一个限制：worker 自己存进项目仓库、又不在任何分支上的内容，两周后可能被那里的 git 清理掉。那可能是一个文件版本；如果一条命令既写文件又提交，也可能是整个步骤。它前后的步骤仍然可读。
- 两条常驻指令放宽了。大范围阅读可以交给使用者已配置好的其他厂商的读取器，它们说的话要对照来源核对过才算数；写代码的工作仍然只在被要求时才交给其他厂商（`configs/CLAUDE.md`、`CODEX_AGENTS.md`、`KIMI_AGENTS.md`）。被某个人卡住的 agent 写入 `.claude/blockers.md` 后继续做别的工作，同一文件里的阶梯规则原本就这么写（`configs/CLAUDE.md`）。
- `land-pr.py` 现在自己查询这个 head 的必需检查：缺少、还在运行或失败时，以退出码 18 拒绝，dry run 也一样。以前它靠代码托管平台来拒绝，而平台会放行可以绕过规则的人（所有者、管理员或指定团队）；`gh pr merge` 只在合并状态为 BLOCKED 时才拦住他们，状态为 UNKNOWN 时（刚推送或默认分支刚移动之后）会直接合并。它读取 ruleset 和经典分支保护、指定 app 的 check run 以及 commit status；状态为 UNKNOWN 时最多等 `--state-wait` 秒（默认 45）。没有绕过规则的参数：要绕过，由人执行 `gh pr merge --admin`。
- `ci-local.py` 把每个没有运行的 job 和步骤都列为 `not tested`，并写明原因（JSON 里是 `not_tested`）。有三种情况以前算 `pass`，现在不算。需要其他平台的 job 会让结果变成 `PARTIAL`。只由定时触发的 workflow 也一样：以前每次本地门禁都会跑它，现在只在 `--all` 或 `--job` 下跑。触发条件读不懂、或一个 job 都读不出来的 workflow 也一样。action 只有全名在名单里才算准备步骤：以前路径里带 `setup-` 就算，所以 `example/ci/setup-and-test` 里的集成测试没有运行，`pass` 里也没有提到。`--job` 运行通过、但漏掉了完整运行会跑的 job 时，文本第一行写 `NARROWED`；JSON 的 verdict 仍是 `pass`，并带 `left_out`。新的 `ci_local_triggers.py` 要么读懂整个 `on:`，要么说明读不懂。旧的读法把引号里的括号也算进去，所以旁边写着 `push: {tags: ["v}"]}` 时，一个会失败的 pull request job 被跳过，而 `guard-pr-create.py` 接受了这份记录。托管的 push 或 pull request 运行本来也不执行的部分（只由 tag 触发的 workflow、`pull_request_target` workflow、`if:` 在那里为假的 job）会列出，但不妨碍 `pass`。pull request 上有 macOS 或 Windows job 的仓库，在 Linux 机器上不再能得到 `pass`：`land-pr.py` 可用 `--allow-partial` 接受这种记录，`guard-pr-create.py` 没有这样的选项。
- 如果一个 job 里只有 `actions/upload-artifact` 步骤设了 `continue-on-error:`，`ci-local.py` 现在会运行这个 job。以前它拒绝整个 job，所以唯一的测试 job 带有这种上传步骤的仓库只会得到 `NOTHING RAN`，`mainline-ci.py` 也会把它的 main 记为红色，尽管没有任何测试失败。本地运行从不上传，因此允许上传失败不会掩盖任何问题。其他带 `continue-on-error:` 的步骤（包括 setup action 和下载）仍然使所在的 job 处于 unproven 状态。
- `ci.yml` 把 `tests/test_self_tests_can_fire.py` 拆成三个 job(`pytest-self-tests-1` 到 `-3`),各自设 `CAN_FIRE_SHARD=k/3`,每个只跑收集到的测试里每三个中的一个(`orchestrator/tests/conftest.py`)。不拆时,这个 job 在负载高的本地 CI 主机上要 930-1,110 秒,超过 `ci-local.py` 的 900 秒单步超时;2026-12-08 有五个本来全绿的 gate 只因这个超时而失败。`tests/test_can_fire_shards.py` 在分片重叠、漏掉测试或 `ci.yml` 少跑一片时失败;对分片规则和 `ci.yml` 的四个变异都会让它变红。
- fast-run 在任务门禁失败的每一个步骤在基线上也失败时挂起该任务，即使基线失败的步骤更多。此前只有完全相同才挂起，所以一个任务的改动修好了红色基线的部分步骤时，它会被打回给 worker，而任务说明写着它失败的每个步骤在基线上也失败。这个 worker 一个也修不了，于是什么都不提交，带着报告阻塞：每个任务花掉一次尝试、产生一份报告，正是 `check_base` 要省掉的代价。这是 2026-12-01 审查 #342 时发现的，还没有哪次运行碰到过；负责人在 2026-12-01 选定了这条规则。被挂起的任务照旧放行：运行中的一次合并让它的步骤在基线上通过，或者一次 `unblock`；放行后的下一次门禁会显示它自己的失败。`red-base` 事件和仓库 `.claude/blockers.md` 里的记录现在列出基线失败的每个步骤，而不只是第一个被挂起任务的步骤（可能更少）。自测里 `steps_that_differ_from_the_base_go_back` 改名为 `a_step_the_base_passes_goes_back`，新场景 `a_head_failing_part_of_its_base_red_is_held` 固定挂起和报告，`orchestrator/tests/can_fire/fast_run.py` 新增 2 个变异，每一个都已证明会让它变红。
- `test_self_tests_can_fire.py` 现在只用抓住某个 fast-run 变异的那个场景来跑它，而不是整套自测。`orchestrator/tests/can_fire/` 里的文件可以定义 `ONLY`，为某个脚本的每个变异写明能抓住它的场景。该变异随后以 `--self-test --only <这些场景>` 运行，其中一个场景必须输出 `FAIL <场景>`：一次没有点名任何选中场景的红色运行不算抓住，所以 `--only` 拒绝自测里不存在的场景、或者在任何场景运行之前就崩溃，都不算。点名的场景都保持绿色时，会再完整跑一次自测，以区分抓住它的场景换了（消息会给出新场景）和根本没被抓住。一个脚本要么给每个变异都点名场景，要么一个都不点；一个已点名场景的脚本新增的变异会失败，并给出要加的那一行。每次变异运行开始前还会删掉该文件缓存的字节码，并且不写新的。自测把被变异的文件作为模块导入时，Python 会复用源文件整秒 mtime 和大小都相同的 `.pyc`，所以运行能在一秒内结束之后，下一个让文件大小不变的变异可能跑的是上一个变异的代码。一次本地门禁抓到过：两个相邻变异都让 `fast_run_engine.py` 变成 81,124 字节，第二个因此通过了。fast-run 的 122 个变异都点名了场景。选法：关掉自测的提前停止后应用变异，让每个能抓住它的场景都失败；有多个时，把每个场景在变异下单独运行一次，取失败最快的那个。原因：fast-run 的自测同时运行所有场景，一次约 68 CPU 秒，单个场景只要 0.1 到 3.3 秒（2026-12-01 测得），而以前每个变异都要完整跑一遍。在托管运行 46660668631 中，这让该套件成为 CI 里最长的 job：1,563 秒，第二长的是 695 秒，其中 1,129 秒是 fast-run 的。在一台 32 核机器上实测，该文件里 fast-run 的 132 个测试现在用 376 秒，之前是 624 秒；剩下的开销记在 TODO.md。
- `committer` 运行的 `.claude/pre-commit.sh` 多检查一个生成物：`mcp-package/skills/`，即 `mcp-package/skills.list` 列出的那些 skill 的副本。它把副本重新生成到临时目录再比较，做法和 `Syntax Check` job 的漂移检查相同。这要几秒钟，所以提交时只有暂存了 `configs/skills/`、这份列表或副本本身才运行；什么都没暂存时（`merge-check.sh` 里，或手动运行）总是运行。副本没更新的情况，在 2026-08-15 到 2026-11-28 失败的 100 次托管运行里出现过 1 次；2026-11-28 还让一次本地 gate 跑到第 8 分钟才失败。
- NOW 模板写明多个会话如何共用这个文件：每个会话只改自己那条工作线的一行，在自己的分支里改；这里出现合并冲突，说明两个分支改了相邻的行，两边都保留。`docs/how-it-works.md` 给出了实测的合并行为。
- `check-roadmap-authority.py` 对 `docs/NOW.md` 适用与其他状态文档相同的规则：开头写明角色，不放未勾的 `- [ ]`，所以它不会变成第二份待办清单。NOW 模板新增 "Needs a decision"（待决策）表，本仓库也有了自己的 `docs/NOW.md`。
- 会话开始时，现在把"当前工作"和过期状态分开。
  - **当前工作。** 仓库可以放一个指针文件 `docs/NOW.md`（或根目录的 `NOW.md`；模板在 `configs/templates/NOW.md`），写正在进行的事。`session-context.sh` 把它注入在 backlog 那一行之前，并标上最后一次提交的日期；超过 14 天没改，会提示会话先跟用户确认。`pre-compact.sh` 在压缩快照里带上它，取代原来的前十条未完成 TODO。在很长的 TODO.md 里，那十条其实是最老的十条，而且在 `pipefail` 下列表末尾常常多出一行错误的 "(none found)"（在本仓库的 TODO.md 上 5 次里有 3 次）。
  - **backlog 标签。** backlog 那一行现在写作 `Next TODO (backlog, not the current task):`。
  - **过期 checkout。** hook 没法把 checkout 拉到上游时，会打出 `⚠ STALE CHECKOUT`，附上 HEAD 的日期、落后的提交数和前几个本地改动，并要求会话告诉用户。fast-forward 失败时，不再宣称 "Auto-pulled"。
  - **handoff。** handoff 被标成快照。标题里写明它写完之后又落地了多少提交。只有当前请求是在接着那项工作时才运行 `/pickup`，并且先核对 handoff 里提到的每个 PR 和分支；`/pickup` 现在也会核对。原来写的是 "Do NOT start new work until pickup completes"。仓库有 NOW 文件时，`/handoff` 会更新其中这项工作的那一行。
  - **Codex。** 插件的会话 hook 注入同一个文件，并给出落后上游的提示，以最近一次 fetch 为准（它从不 fetch）。
  - **原因。** 2026-11-28 在另一个仓库实测：一个会话开在落后上游 577 个提交（四天）的 checkout 上，唯一的提示只是 "skipped auto-pull"。它还被要求先接着一个 11 小时前的 handoff 干活；那份 handoff 说某个 PR 还开着，而那个 PR 在 handoff 写下之前 97 分钟就已经合并了。
- `land-pr.py` 合并前会在合并结果上运行仓库自己的 `.claude/merge-check.sh`，失败则以 22 退出、不合并。检查在 `git merge-tree` 写出的那棵树（带两个父提交）的临时 worktree 里运行，所以能看到两边各自都没有的东西；没有这个脚本的仓库照旧合并，输出里会写明。它针对的是整棵树的性质：两个各自在自己 head 上通过的 PR，合在一起才越线。2026-11-26 就有三对这样的 PR（`tests/test-hooks.sh` 到 1,503 行，`tests/test-kimi-hooks.sh` 到 1,577 行，`configs/CLAUDE.md` 超出字节上限 80 字节），让 Clade 的 main 连红 2 小时 44 分、连续 11 次推送。Clade 自己的脚本跑五个生成物漂移检查、`test_conventions.py` 和 `test_codex_plugin.py`，约 3 秒；在那三次合并上重放，三次都会拒绝，在今天的 main 上通过。检查卡住时，超过 `--merge-check-timeout`（600 秒）连同整个进程组一起结束。
- `design-lint.py` 在 1,500 行上限处拆分，行为不变（#284）。它原有 1,489 行，留给下一次改动的只剩 11 行。source 通道移到 `design_lint_source.py`（633 行），两个静态通道共用的五个部件移到 `design_lint_common.py`（98 行）；`design-lint.py` 保留 CLI 以及 deck、render 和 html 通道（818 行）。CLI 从自己所在的目录导入这两个模块；Codex 插件的 `artifact` 技能现在也带上了这两个模块，否则它的副本会报 `ModuleNotFoundError`。
- `pre-tool-guardian.sh` 在 1,500 行上限处拆分，它加载的每一部分都失败即关闭（#286）。这个 hook 原有 1,496 行，下一个守卫已经放不下。rm 规则逐字节移到 `hooks/lib/rm-guard.sh`，force-push 遍历移到 `hooks/lib/force-push-walk.sh`，hook 本身现在是 726 行。如果某个库缺失或什么都没定义，含 `rm` 一词的命令、或可能推送的命令会被拒绝，并点名缺失的文件；之后的规则照常运行。不可能推送的命令不再加载 force-push 遍历。
- `ci-local.py` 现在同时跑一个 workflow 的各个 job，每个 job 用一份独立的 checkout 副本，就像 hosted 运行给每个 job 一台独立的机器：只要每个 job 都有空位，一次 gate 的耗时约等于最长的那个 job，而不是所有 job 之和。不能共用一棵工作树，因为本仓库的 self-test 变异测试会原地改写脚本、运行、再改回去。副本是对 checkout 的 `git clone --shared`：同名分支及其上游、checkout 的 remote 及其跟踪引用、已跟踪文件的改动（不论是否暂存），以及 git 不忽略的未跟踪文件。每个副本 job 有自己的 python 环境，在 `--clean-home` 下还有自己的 HOME。运行结束或被中止时这些都会删除；每个 job 的输出在它结束时一次性打印。`--jobs N` 限制同时运行的数量（默认：所有 job，最多 CPU 数的一半）。`--jobs 1`、只有一个 job 的运行，以及副本装不下的 checkout（不是 git、是某个 checkout 的子目录、有 submodule、用 Git LFS）仍和以前一样，在 checkout 本身里一次跑一个 job。记录里的 `seconds` 现在是整次运行的墙钟时间，新增了 `job_seconds`、`jobs_at_once`、`workspace` 和 `workspace_why`。`tests/test-ci-local-parallel.sh` 钉住了这些行为，去掉其中 23 个守卫的任何一个都会让它变红。
- `ci-local.py` 的默认步骤超时现在在步骤运行期间跟随主机负载，而不只在开始时取一次：每 30 秒复查一次，只升不降。这样，开始之后同时运行的 job 带来的负载，或步骤中途启动的其他用户的任务，会抬高超时，而不会被当成卡死。被一阵已经过去的负载高峰拖慢的步骤，保留高峰时算出的超时。`--timeout N` 仍然固定超时。超过被负载抬高的超时而失败时，两个值都会写出（`exceeded the …s step timeout, raised from …s with the host's load`）。`tests/lib/ci-local-flaky.sh` 里三个经由 `main()` 的用例钉住了这些行为，去掉其中六个守卫的任何一个都会让它们变红。
- 八个按变异体逐个重跑自身的测试套件现在共用一个调度器 `tests/lib/mutant-dispatch.sh`：任何一个正在跑的变异体结束，就立刻启动下一个。此前每个套件各带一份同样的循环，总是等最早启动的那个变异体，因为 bash 3.2（macOS 的 bash）没有 `wait -n`；于是一个慢变异体会让其他槽位一直空着。在一台 32 核 Linux 主机上（2026-11-28），这八个套件合计用时 818 秒，改动前是 947 秒：`tests/test-ci-local.sh`（CI 里最长那个 job 唯一的套件）417 秒对 466 秒，`tests/test-sync-link-projects-remote.sh` 70 秒对 97 秒，通过的断言完全相同。调度器用 `kill -0` 判断一个变异体是否结束，因为 bash 会自己回收结束的后台任务，并为 `wait` 保留它的退出码；这一点在 bash 3.2.57 和 5.2.21 上都实测过，包括普通退出码和 SIGKILL。`tests/test-mutant-dispatch.sh` 固定了这一行为，在两种 shell 上都通过，包括它的五个变异和一个不改变行为的对照。
- `ci-local.py` 默认在 PARTIAL、FLAKY 或 NOTHING RAN 时以 2 退出（#293）。只报告的那一周（2026-11-06 至 11-13）已经结束，`--no-strict` 保留原来的退出码 0。本仓库自己的本地运行原本接不住这次切换：在没有失败的 16 次运行里 16 次都是 PARTIAL（一台主机，2026-11-26），每次都卡在 Sibling facts 步骤，因为它的 `${{ }}` 表达式 ci-local 无法求值。这个步骤现在读取 `$GITHUB_EVENT_NAME` 和 `$GITHUB_BASE_REF`，并且只在缺少 `HEAD~1` 时才加深克隆，所以在本地运行无需 fetch。`mainline-ci.py` 按 verdict 归类退出码 2（partial 算绿，flaky 算 flaky），因此 partial 的 main 不会被当成红色去二分。
- 状态栏不再读取 `task-eta.py` 的生存模型（#275）。2026-11-23 起状态栏不再显示时间区间，模型只剩 `--json` 在用。但状态栏每次调用仍会打开模型文件；模型缺失或已过一天时，还会在后台启动一次重新拟合（450 个 transcript 耗时 6.3 s）。模型损坏时，状态栏这一段会变成空白。现在只有 `--json` 读取并重拟模型，无论模型存在、缺失还是损坏，状态栏显示都一样。
- Claude Code 的 status line 现在按分屏宽度排版，只留扫一眼需要的信息。Claude Code 会把 `COLUMNS` 设为分屏宽度；在 29 列的 tmux 分屏里，旧的一行只显示 `faceswap-platform-100 gi…`，看不到任务。现在放不下时先去掉最不重要的部分（drop-in 段、额度的重置时间、截短的分支、在等的后台任务类型、截短的目录、分支、额度），任务时间始终保留。`git:(…)` 标签去掉了；任务段忙时是 `25m`，等 Workflow 时是 `20m workflow`，在 Monitor 声明的超时之内是 `12m monitor ≤8m left`，空闲时什么都不显示：没有 `run`/`wait`/`idle`，没有后台任务的已运行时间，也没有剩余时间范围。在留出的一周（2026-11-12..20，221 个任务）上，这个范围宽 8–28 倍，说明不了该不该等；`task-eta.py --json` 里仍然有它。
- `/artifact` 页面现在把负责人需要知道的东西放在最前面，`artifact-lint.py` 也会检查。标题下第一块是 lead（`id="bottom-line"`）：先写结论，再写负责人要做或要决定什么，没有就写「不需要你做什么。」；署名、出处和版本说明移到页脚。工作日志的页头顺序改为 Human TODO · Blockers · Now · Goal（原为 Goal · Now · Human TODO · Blockers）。lint 新增 `lead`（FAIL）：标题之后 100 个单位内（约 100 个英文词或 200 个汉字；导航、目录栏等隐藏元素里的文字不计，标题本身写了要你做什么就算 lead）找不到 lead，或工作日志把 Goal 或 Now 放在 Human TODO 之前；以及 `lead-ask`（WARN）：lead 没写负责人要做或要决定什么。除了声明为 `reference` 或 `landing` 的页面，两者适用于所有页面：论证型页面、工作日志、没有声明类型的页面，以及声明了 lint 不认识的类型的页面。`deck`（WARN）现在在 lead 之下找摘要：lead 自己的段落（在 lead 块里，或以 `Bottom line:` / `Needs you:` 开头）不算摘要，也不再占用查找摘要的位置；`tldr` 区块或 `TL;DR` 标题是 lead，也不再顶替摘要。FAIL 会改变退出码，所以以前通过的页面现在可能不通过：本仓库自己的五个 `docs/artifacts/` 页面都没过 `lead`，其中两个以前没有任何 FAIL。改动前的测量：一个内部 artifact hub 上最近的 54 个页面，由两位独立评审对照手机和桌面截图判断，两位都只通过了 1 个。`/artifact` 的第一屏评审现在要求：只看手机第一屏说不出负责人要做或要决定什么，页面就判为 NEEDS_REVISION。
- `/radar` 现在也按点赞数排序，看从业者实际在读什么，不再只靠查询词能搜到的内容。扫描这一步新增“热度检查”：用 `hn.algolia.com` 的 `search_by_date` 跑八个 Hacker News 查询，取 150 赞以上的最新帖子，只留和编程智能体、它们的工具与安全、模型发布相关的，逐条与 ledger 比对，报告里写明 ledger 原本已有几条。2026-11-16 实测：前 30 天这样的帖子共 40 条，ledger 原有 8 条；当天早上的扫描漏掉了三条 Claude Code 安全报告，分别有 1,616、1,014、627 赞。40 条的清单见 `docs/research/2026-11-16-attention-pass.md`。`tests/test-radar-cron.sh` 现在会在技能点名的域名不在无人值守运行的 WebFetch 白名单里时失败。
- Kimi Code 底栏和 `/codex-usage` 的分支改为红色、不带 `git:(…)` 标签，与 Claude Code 状态行（#260 起）一致；`/codex-usage` 紧凑视图在 pace 前补上缺失的空格（`xingyushen main -9% (6d)`，原为 `xingyushen git:(main)-9% (6d)`）。`codex-usage setup` 和 `kimi-usage setup` 现在写入符号链接指向的 `config.toml` / `tui.toml`，不再用一份独立副本替换链接（之前会让 Codex profile 与共享配置脱钩）。
- Kimi Code 现在能拿到 Clade 的工程规则和两个原生角色 agent。此前 `install.sh` 只把通用版 `configs/AGENTS.md` 合并进 `~/.kimi-code/AGENTS.md`，三个运行时里只有 Kimi 从未被告知如何验证、交付、用 `committer` 提交、运行 `ci-local.py` 或委派。现在改为合并 `configs/KIMI_AGENTS.md`，做法与 Codex 的 `configs/CODEX_AGENTS.md` 相同：章节一致，用 Kimi 自己的工具名和权限模式，不含任何依赖 Claude 专属机制（Workflow、ScheduleWakeup、Monitor、Artifact）的内容。`~/.agents/AGENTS.md` 仍是通用原文。`configs/kimi-agents/` 新增 `clade-explorer`（只读探索；Kimi 会强制执行它的工具白名单，因此它调不了 Edit、Write、Bash）和 `clade-implementer`（bounded-implementer 的约束，verifier 只读）。两者都声明空的 `subagents` 列表，Kimi 2.6.0 据此禁止递归委派；两者都不写模型，由 Kimi 自己的子代理模型绑定决定。`test_native_delegation_agents.py` 让 Kimi 的 implementer 与 Claude、Codex 版受同样的约束语句检查，并按 Codex 的章节清单检查指令文件。由 Kimi K3.1 Pro（max）实现，Claude 验证（重跑测试，六个守卫变异均变红）。
- Kimi Code 现在运行 12 个 Clade hook 挂载，此前只有 1 个。`configs/kimi-hooks/decision-to-kimi.sh` 原样运行 Claude 风格的 hook，并做双向协议转换。Kimi 的协议与 Claude Code 只有事件名一致（读自 Kimi 2.6.0 的打包源码）：`prompt` 是内容 parts 数组；Edit/Write 的路径参数叫 `path`；不认 `additionalContext`、`updatedInput`、`systemMessage`；只有 UserPromptSubmit 能注入上下文；SessionStart 的结果被丢弃；PostToolUse 是 fire-and-forget。已移植：危险命令拦截、linter 配置保护、密钥提示、纠错检测、edit-shadow 与 revert 检测（revert 检测改挂 PostToolUse，不给每次 Bash 调用加延迟）、会话 baseline 与清理、stop-check、memory-sync，以及会话上下文。会话上下文改在每个 Kimi 会话的第一条 prompt 时注入一次，因为 Kimi 会丢掉 SessionStart 的输出。`install.sh` 从一份声明式列表写入这些挂载，按事件、matcher 和命令判重，只装过旧拦截器的机器重装后正好得到这 12 个，没有重复。其余 27 个未移植，每个的原因和对应的 Kimi 源码位置都记在新的 `docs/kimi.md` 表里（没有 Workflow 工具、每轮只允许一次 Stop 续跑、PostToolUse 的上下文到不了模型、不支持 prompt 型 hook、Notification 没有触发方）。`correction-detector.sh` 和 `revert-detector.sh` 保留 Kimi `session_<uuid>` 会话 id 里的下划线。`tests/test-kimi-hooks.sh`（74 个用例，旧代码上 41 个失败）用 Kimi 格式的输入跑 `install.sh` 实际写入的命令。由 Kimi K3.1 Pro（max）实现，Claude 验证（重跑测试，六个转换层变异均变红）。
- Codex CLI 现在除了 plugin 自带的 2 个 hook，还多了 10 个 Clade hook 挂载。此前 Codex 下只运行 plugin 的会话上下文和危险命令拦截；纠错链路、密钥提示、linter 配置保护、stop-check 和 memory-sync 在 Claude Code 和 Kimi 下运行，在 Codex 下从未运行。`configs/codex-hooks/decision-to-codex.sh` 原样运行 Claude 风格的 hook，并转换 Codex 0.169.0 的不同之处（读自 `rust-v0.169.0` 源码）。Codex 改文件只用一次 `apply_patch` 调用，里面是整段 patch，所以转换层按文件逐个以 Edit 或 Write 调用运行 hook，路径为绝对路径。删除变成 old/new 都为空的 Edit，移动把新旧两个路径都交给 hook，任一文件被拒即整体被拒。PreToolUse 的 deny 必须带非空理由，且 Codex 没有 `ask`，所以转换层会补一个理由，并把 `ask` 转成 deny。已移植：linter 配置保护、密钥提示、纠错检测、edit-shadow 与 revert 检测、会话 baseline 与清理、stop-check（Codex 的 Stop 输入带 `stop_hook_active`）以及 memory-sync。危险命令拦截和会话上下文仍由 plugin 的 Python 版本负责，不会各跑两次。`install.sh` 把这些挂载追加到 `~/.codex/hooks.json` 中用户已有分组之后，已有信任键对应的下标不变。没有新增内容的重装不改动文件，逐字节相同。JSON 无效、`hooks` 类型错误或没有 Python 时不动文件，只打印一行警告。安装器从不写入信任状态：所有者在 Codex TUI 中用 `/hooks` 审核前，新 hook 不会运行。其余 27 个挂载未移植，每个的原因和对应的 Codex 源码位置都记在新的 `docs/codex.md` 表里。`tests/test-codex-hooks.sh`（90 个用例，旧代码上 84 个失败）用 Codex 格式的输入跑 `install.sh` 实际写入的命令。它还逐个移除 18 个转换层守卫和 9 个合并器守卫，要求每移除一个测试都变红。由 Kimi K3.1 Pro（max）实现，Claude 验证（对照源码核对了 Codex 相关结论）。首版测试的转换层覆盖被它自己的重装覆盖掉了，所以有两个转换层变异存活。审查修好了覆盖，并补了 15 个用例。
- `configs/scripts/kimi-skill-compat.py` 报告哪些 Clade 技能在 Kimi Code 下需要适配、哪些无法运行。它静态扫描每个技能的 `SKILL.md`、`prompt.md`、`references/` 和 `scripts/`，每条规则都注明所依据的 Kimi 2.6.0 源码事实。技能分为 **native**（不使用 Claude 专有原语）、**adapted**（只使用有 Kimi 对应物的原语，如 `TodoWrite` → `TodoList`、`WebFetch` → `FetchURL`、`Task` → `Agent`）、**degraded**（使用没有 Kimi 对应物的原语，但只在“如果可用”、可选或回退的守卫之后）和 **claude-only**（无守卫地使用这类原语，例如 Workflow 或 `claude -p`）。front matter、注释或对比两个运行时的文字中出现的名称不算使用。本仓库中 148 个技能：114 个 native、13 个 adapted、6 个 degraded、15 个 claude-only。只报告、仅用标准库，支持 `--json`、`--skill NAME` 和 `--self-test`；53 个变异在 `orchestrator/tests/can_fire/kimi_skill_compat.py`。由 Kimi K3.1 Pro（max effort）实现；Claude 验证（在 2.6.0 bundle 中重读了所依据的 Kimi 源码事实；can-fire 套件中每个变异都让自检变红）。
- Kimi 不再向模型提供依赖 Claude 专有机制的技能。此前 `install.sh` 把 Kimi 的 `extra_skill_dirs` 直接指向 `~/.claude/skills`，Kimi 因此列出全部 148 个技能，其中 15 个依赖 Workflow、`claude -p`、Claude hook 或 `context: fork`，在 Kimi 里无法工作。`install.sh` 现在从 `kimi-skill-compat.py --json`（见上一条）读取 claude-only 列表。Kimi 技能发现改用 Clade 管理的 `~/.kimi-code/clade-skills` 视图，Claude 的同步技能仓库保持逐字节不变。普通技能和未知的用户技能使用符号链接；claude-only 技能使用带禁用标记的副本，支持文件继续链接到源目录，源文件已有的禁用设置保持不变。只有规范的单行 Clade `extra_skill_dirs` 值才会被插入或迁移；带引号、多行、嵌套、自定义或有歧义的根值均逐字节保留。Python 3.11+ 在写入前验证原始及更新后的 TOML、目标值以及所有无关根键和表。缺失或未闭合的 front matter 只会省略对应的 claude-only 技能，不会产生 traceback，也不会留下过期视图项；这符合 Kimi `catalog/parser.ts::parseSkillText` 对 `name` 和 `description` 的要求。由 Kimi K3.1 Pro（max effort）实现；Claude 验证（修复了两个复现的缺陷：多行 `extra_skill_dirs` 被重复插入键导致 config.toml 无法解析，以及缺失 front matter 时 claude-only 技能仍对模型可见；在 2.6.0 bundle 中确认了 `parseSkillText` 的行为；审查方变异均变红，包括 native→claude-only 转换时原本会经视图符号链接写入源技能目录的情形）。
- Kimi 的常驻指令现在把 Clade 技能里用到的 Claude Code 名称对应到 Kimi 自己的工具（`TodoWrite` → `TodoList`、`WebFetch` → `FetchURL`、`Task` → `Agent`、`${CLAUDE_SKILL_DIR}` → `${KIMI_SKILL_DIR}` 等共 11 项），写在 `configs/KIMI_AGENTS.md` 的一个小节里。有测试保证这份列表与 `kimi-skill-compat.py` 中带映射的规则完全一致，两者不会各自漂移。安装汇总现在统计 `~/.kimi-code/config.toml` 里挂载的 Clade hook（12 个），不再统计 `~/.kimi-code/hooks/` 里的适配器文件（2 个）。`docs/kimi.md` 补上了 agents 的说明，并记录了安装后的实机验证：首个 prompt 带上了会话上下文，guardian 和 linter-config 两个拦截都生效，普通写入正常放行。`kimi -p` 下每次子代理调用都立即超时，这是 Kimi print 模式自身的缺陷。其余后续事项见 `TODO.md`。
- `kimi -p` 下的子代理恢复可用。Kimi 2.6.0 的 print 模式把未设置的 `subagent.timeoutMs` 填成 0，而 Agent 工具直接拿这个 0 去设 `setTimeout`，于是每次 Agent 调用都立刻报 "Agent timed out after 0 hours"。`install.sh` 现在写入 Kimi 自己的默认值 `[subagent] timeout_ms = 7200000`：交互模式本来就用这个值，print 模式也不会再覆盖它。代价是 `kimi -p` 下子代理最长两小时，而 print 模式原意是不限时；调大 `timeout_ms` 即可放宽。swarm 不需要处理，它的执行器把 0 当作不设定时器。用户已设置的值，无论哪种 TOML 写法（带引号的键、点号键、内联表），都不会被改动。行扫描无法安全读懂的配置会被跳过，并只打印一条说明：未闭合的字符串或数组、根层级的点号 `subagent` 键、无法解析的文件。有 Python 3.11+ 时，写入前会同时解析原文件和新文件，并要求其他所有值不变。`tests/test-kimi-hooks.sh` 的用例从 74 个增加到 113 个。由 Kimi K3.1 Pro（max effort）分两轮实现，Claude 验证。Claude 复现了第一轮的四种写法，它们会让 `config.toml` 无法解析或悄悄改掉字符串的内容；还在 2.6.0 bundle 中确认了 swarm 的行为。Claude 另外补了方括号深度检查，使 `["a"]` 这样的数组元素不会被当成表头，它的三个变异都让测试变红。

- 全局模板的 Workflow 规则新增一条：在每个 agent 的 brief 里写明它自己的子目录。同一个 Workflow run 的所有 agent 共用一个会话 scratchpad，文件名由 agent 自己按惯例取：作者主机上 560 个多 agent run（2026-10-08 → 11-09）中，有 24 个出现同时存活的 agent 写同一路径，某个 run 的 10 条 lane 在 30 秒内都写了 `crawl.py`，还有两个开 PR 的 agent 从共用的 `pr-body.md` 读回了别的 PR 的正文。没有确认出错的 PR，两次险情都是 agent 自己发现的。这对应 Anthropic《The components of agent memory》（2026-11-06）里"一页一个写者"的结论：多个 agent 覆盖同一张共享表时，57 条评分事实只保住 41 条；每页一个写者时 57 条全部保住。

- `paper-reviewer` 新增第七个维度：完整性审计，参照 ScientistTwo（arXiv:2609.19644，§4.2）用于自身论文的 CoE Integrity Audit。它把每个关键数字追溯到产生它的文件，并在称其为"实测"之前读取该文件的守卫字段（`RUN_STOPPED`、`DO_NOT_INFER`、`control_passed`、smoke/partial 标记）。它核对评测是否符合论文声明的划分与协议，并通过免费、无需 key 的 arXiv、doi.org 和 Crossref 接口核对每个 `.bib` 条目确实存在。它双向对照方法章节与代码，并检查论文归功于某个组件的增益是否有只移除该组件的消融实验支撑。评审文件新增 Integrity Audit 表，结论为 PASS / FAIL / INCOMPLETE，未能运行的检查只会让结论成为 INCOMPLETE，绝不会是 PASS。评审文件还新增 Rebuttal Plan，把每条弱点转成一个补充实验，附命令与状态。若 memory 显示它评审过此前的稿件，它会说明自己的打分属于 in-distribution，并建议由未见过此稿的评审做最终阅读。`docs/how-it-works.md` 曾把该 agent 标为 Sonnet，而其 frontmatter 写的是 `model: opus`，现已改正。

- `ci-local.py` 会把失败的 step 用同样的命令、环境变量和目录重跑一次；重跑才通过的 step 记为 **FLAKY**，绝不算绿色。它所在的 job 不算失败；摘要行显示 `FLAKY`（unproven lane 的优先级更高，此时显示 `PARTIAL`，但仍列出 flaky step），另有一行以 `Job › Step (first exit N)` 的形式列出每个 flaky step，并附上第一次运行的输出；`--json` 新增 `verdict: flaky` 和 `flaky: [{job, workflow, step, first_exit, first_output_tail}]`。两次都失败的 step 仍按失败处理，报告重跑的退出码和输出，`failed[].first_exit` 记录第一次的退出码。超过 step 超时的 step 不重跑。`--no-rerun` 关闭重跑。`--strict` 遇到 FLAKY 时与 PARTIAL 一样 exit 2；只报告期内默认退出码仍为 0。`/green` 把 flaky step 当作需要调查的失败，绝不算已修复。动机（实测）：在负载约 80 的主机上，`tests/test-context-policy-install.sh` 的 206 个用例中有 1 个在完整运行中失败一次，立即重跑 206/206 通过；那次运行报告 FAILED，却没有任何记录说明这是一次 flake。
- `bounded-implementer` 及其 Codex 对应的 `clade_cheap_worker` 现在把 verifier、它运行的测试和这些测试的 fixture 视为只读。被委派的实现者可以新增测试用例，但不得削弱、跳过、删除或重新基线已有的断言或 fixture；verifier 看起来有误时，向 lead 报告，而不是改它。这是一条指令，不是强制控制。实现阶段的模型档位 A/B（在 8 个有已知答案的回放修复上比较 Opus 5.5 xhigh、Sonnet 5 medium 和 Opus 5.5 medium）已连同运行脚本写好并排队，尚未运行，等待额度决定：`docs/research/2026-10-23-workflow-effort-and-reader-ab.md`。
- `ci-local.py` 不再在跳过了它无法复现的 lane 时报告绿色。使用 `services:`、`container:`、`strategy:`、reusable workflow 或 `run: shell: bash` 以外的 `defaults:` 的 job，`runs-on:` 或 job 级 `if:` 无法在本地求值的 job，以及 `if:` 或 `${{ }}` 表达式无法在本地求值的 step，现在都记为 **unproven**：摘要行显示 `PARTIAL` 并列出它们，`--json` 新增 `verdict`、`unproven` 和 `partial` 字段。一个 job 都没跑的运行显示 `NOTHING RAN`（`verdict: none`），不再算 pass。step 级 `if:` 不再让整个 job 被跳过：在成功路径上 `always()`、`success()`、`!cancelled()` 照常执行，`failure()` 跳过；job 级和 workflow 级 `env:` 现在也会传给各 step，而 step 只是继承来的非 secret `${{ }}` 值在运行时会被 unset，其通过记为 unproven。需要 repository secret 的 step（在 step 上声明、从 job 或 workflow env 继承，或在 `run:` 中使用）在本地一律不执行（缺了它，工具会回退到本机自己的 `~/.aws`、`gh auth` 或 `~/.npmrc` 凭据），记为 unproven。checkout、cache、artifact 上传/下载和 `setup-*` 以外的 action step 是 unproven 的 gate，因此只靠 lint action 或本地 composite action 把关的 job 不再算 setup-only 跳过。job 级 `if:` 只有在每个 push 和 pull_request 上都为假时（schedule/dispatch 层级、`failure()`）才算有理由的跳过。像 GitHub starter 模板那样把 `-` 与 `steps:` 对齐的 step 现在也能解析。以大写字母或 `_` 开头的 job id、带引号的 id 和后面跟注释的 id 现在都能被识别，不再并入上一个 job；解析器读不懂的 job 主体记为 unproven。只有当 workflow 没有 push 或 pull_request 触发器时，`pull_request_target` 才算只在 GitHub 端运行；触发器解析会忽略注释，也认得带引号的 `"on":`。`--strict` 遇到 PARTIAL 或 NOTHING RAN 时 exit 2；默认退出码在为期一周的只报告期内仍为 0。`/green` 把两者都视为不绿。
- 为中英文 README 增加工作流示意、首次检查和仓库地图，明确原生入口、MCP bridge 与可选适配器的边界。
- 仓库上手规范现在检查社区入口是否可用、入门任务是否具体，以及文档是否对应读者实际能获取的版本。`document-release` 也可在发布前处理 README 和开源上手优化，`orchestrate` 会把相关检查写入任务验收条件。

- Workflow 指引现在把只读、不碰主机的阶段交给 `agentType: "wf-reader"`。在 2026-10-23 A/B 的 15 道已知答案题上，它和默认 agent 一样准确，首轮上下文从 95.8k 降到 5.4k token；#160 之后它的 Bash 由 frontmatter 钩子限制在只读白名单内，而不只是靠指令。在 bypassPermissions 父会话下的实测中，钩子拒绝了 `touch`、`git commit` 和 `gh pr comment`，读命令照常运行，没有任何写入。规则旁写明了限制：钩子关闭的环境下不生效，插件副本 `clade:wf-reader` 没有保护。写入类阶段保持默认类型。TODO.md 新增 `configs/CLAUDE.md` 的大小门禁：六天内从 20.3k 涨到 24.1k 字符，安装后的全局文件预计达到 39.5k，接近 Claude Code 40k 的单文件上限。

- `workflow-scorecard.py --ledger [PATH]` 现在保存会随 transcript 一起消失的数字，`--ledger-summary` 负责读回。Claude Code 30 天后删除 transcript，到 2026-10-22 已无法从磁盘复现指南里的主要数字。ledger 为已结束运行的每一次结束追加一行到 `$CLAUDE_CONFIG_DIR/workflow-scorecard/runs.jsonl`（未设置或为空时为 `~/.claude/…`），按 API 调用计数、不含逐 agent 明细；扫描现在也会读取该配置目录自己的 `projects/`。ledger 只追加、加锁写入，仍在运行的不写入：最后一次启动收到终止状态的 task-notification，或 24 小时无变化，才算结束。以同一 run id 恢复后再次结束的运行会新增一行（作者主机上 358 个 run id 中有 5 个启动过两次），读取时每个 run id 取最后一行。`--ledger-summary [PATH] --recorded-before WHEN` 从这些行算出指南引用的数字，之后即使追加了新行，依据 ledger 给出的数字仍可复现。`--outcome` 对 6 小时窗口已关闭的已结束运行的每一次结束，输出主人随后在主会话里输入的消息，JSONL 格式、`label: null`，供每周人工标注；恢复过的运行，较早的那次结束也有自己的窗口，到重新启动时关闭。消息按 2026-10-22 审计的定义筛选，先经 redact.py 脱敏再截到 300 字符，无法输出的运行在 stderr 计数。指南数字已在所有位置按 `--ledger-summary --recorded-before 2026-10-24T03:34Z` 的输出重新给出：2026-09-22 → 10-24 UTC 开始的 285 次并行运行（4,038 个 agent、394 小时，作者的两个 profile）中，单 agent 独跑占 makespan 的 52.4%，其中单 agent 阶段 35.5%、拖尾 16.9%；285 次中有 108 次因拖尾损失 15% 以上。2026-09-02 的旧数字只留在研究记录中，标为历史。新增 54 个变异，每个都使自检变红，新检查在旧版 scorecard 上失败。
- 在钩子正常运行的会话里，`wf-reader` 的 Bash 只读现在由控制保证，而不只是靠指令。agent frontmatter 里的 PreToolUse 钩子 `configs/hooks/wf-reader-guard.sh` 默认拒绝，只放行读取白名单：`cat`、`head`、`tail`、`grep`、`ls`、`wc`、`cut`、`tr`、`stat`、`jq`、`diff`、`echo`、`pwd`、`cd`；只打印行范围的 `sed -n`；不带写入或执行选项的 `rg`、`find`、`sort`、`uniq`、`file`；只读 `git`（`log`、`show`、`diff`、`status`、`rev-parse`、`ls-files`、`grep`、`blame`、`cat-file`、`branch --list`、`tag --list`、`remote -v`）。命令可用 `|`、`&&`、`||`、`;` 串联，输出只能重定向到 `/dev/null`。命令替换、`$` 展开、解释器、子 shell、here-document 和 `VAR=` 前缀一律拒绝，拒绝理由会让 agent 改用 Read 工具。在 Claude Code 2.1.283 二进制中，frontmatter 钩子只注册到该 agent 自己的会话，无法加载的 PreToolUse 条目会让整个 agent 不加载；钩子以 `bash … || exit 2` 运行，脚本缺失时拦截调用，而不是放行。它堵住的写入路径中有三条在作者机器上实测确认：GNU sed 的 `sed -n -- 'w out'` 会写文件，`sort --ou=` 会被当成 `--output`，`git grep --open=cat` 会运行该程序。`tests/test-wf-reader-guard.sh`（178 个用例，bash 3.2 下同样通过）覆盖放行、拒绝两个方向和接线，`test_self_tests_can_fire.py` 中 54 个变异每一个都能让它变红。不受保护的两种情况：插件副本 `clade:wf-reader`（插件加载器会忽略插件 agent 的 `hooks:`），以及钩子被关闭的会话（任一 settings 文件设了 `disableAllHooks`，或托管策略设了 `allowManagedHooksOnly` 或 `strictPluginOnlyCustomization`）；这两种情况下 agent 照样加载。在实机冒烟测试确认写入被拒之前，该 agent 仍不采用。doc-align 现在也跟踪 README 中以「N hooks ship」和「（共 N 个）」结尾的 hook 数量行，其中一处此前被漏掉。

- `pre-tool-guardian.sh` 及其 Codex 镜像不再让 here-string 藏住推送到 main 的 force push。此前单独的 push 会被拦截，`read -r b <<<"$(date)"; git push --force origin main` 却被放行：force-push 解析在第一个 `<` 处跳过 `<<<`，第二个 `<` 随即被当成 heredoc 开头，吞掉下一个引号或之后的所有行。对第一版修复的审查发现了它引入的四处回归，以及九种更早就存在的藏匿方式。这些在两个守卫中全部修复，验证过程中另外发现的三处也一并修复。现在的解析能读懂算术（`$((1 << 20))` 是移位，不是 heredoc），把 heredoc 结束符当作完整的词，把未加引号结束符的 heredoc 正文当作会展开的文本，带引号或不带引号的命令替换都会解析（反引号在下一个反引号处结束），还能读懂 `$$`、`$'…'`、`$"…"`、`case` 模式以及紧贴 ref 的重定向（`main>/dev/null`）。`cd` 只有在它所在的替换、子 shell、管道或 `||` 之外才算数，因此在 main 上 `ROOT="$(cd … && pwd)"; git push --force` 重新被拦截。此外还能识别赋值前缀（`SHELL=/bin/bash`）、`sudo -u git`、`su -c`、`bash -c`/`eval`/`ssh` 字符串内的引号、`git pu""sh`、`--mirror`、`heads/main`、覆盖 main 的通配 refspec、由 `$( )` 计算出的 ref，以及在 git 命令行上给出的配置：`-c alias…`（包括别名链）、`-c remote.*.push`、`GIT_CONFIG_KEY_n`/`GIT_CONFIG_PARAMETERS`。`tests/test-pre-tool-guardian.sh` 新增 120 个用例，每个都同时断言两个守卫，其中 84 个在旧版上失败。`test_hook_guards_can_fire.py` 为每个守卫新增 81 个变异，均已验证会变红。用作者机器上全部记录中 259,057 条去重 Bash 命令回放，只有 2 个判定变化，都是针对这道防护的探测命令；在 mawk、busybox awk 和 BWK awk 20231127 下均无崩溃，两个守卫也无分歧。两个模糊测试在真实 shell 下运行了 24,509 条命令，没有发现回归，漏判都是已登记的问题。push 的 awk 程序改为单引号字面量，每次 Bash 调用比修复前快 3.5 ms（含 `$'…'` 字符串的命令慢 1.0 ms）。Codex 插件的缓存标记已刷新，安装时会拿到修复后的镜像。
- 将仓库入口设为跨项目标准：按产品方向调研实际页面，展示可信的产品素材，
  验证首次使用路径并梳理仓库和文档导航；同步到全局规则、模板与文档工作流。

- 按客户端选择和首次工作流重写中英文 README；补充安装验证、安装器影响、
  排障步骤和贡献入口。

- `rule-injector.sh` 不再经由符号链接注入第三方包自带的规则。原先跳过第三方目录（`node_modules`、`vendor`、`third_party`、`site-packages`、`.git`）只看写出来的路径，所以 `repo/linked -> node_modules/pkg` 能通过检查，嵌套遍历随即注入了 `node_modules/pkg/.claude/rules`（2026-10-23 由 effort A/B agent 发现）。现在每个含 `.claude/rules` 的嵌套目录还要按物理路径（`cd DIR && pwd -P`）、相对项目根的物理路径再判一次。物理路径落在项目之外的目录也不扫描，名字以项目名开头的同级目录（`app` 与 `app-shared`）同样算在外面。两次判断都只看根目录以下的部分，所以根目录本身位于 `node_modules` 里的项目仍会加载自己的嵌套规则，通过符号链接打开的项目根（或 macOS 的 `/tmp`）也照常加载。任一判断不通过即跳过，因此经 `node_modules` 链回项目内的 workspace 链接会因名字被跳过。开销：只解析含 `.claude/rules` 的目录，每次调用每个目录只解析一次。套件的 30 条规则 × 40 个文件计时用例里没有这种目录，每次调用创建的进程数与修改前相同，都是 21 个；40 个不同的嵌套规则目录多出 41 个子 shell，约 25 ms。`tests/test-rule-injector.sh` 新增 6 个用例，其中针对缺陷的 2 个在旧 hook 上失败。新增的 6 个变异各自都能让套件变红，其中一个针对项目外判断里的路径分隔符。变异工具现在支持多组锚点，因为“不越过项目根”这一性质现在由两道检查共同保证。

- `committer` 现在只推送到与本地分支同名的远端分支，并使用显式 refspec `<remote> HEAD:refs/heads/<branch>`。原来的裸 `git push` 会把提交推到分支跟踪的任何地方。用 `git worktree add -b X <path> origin/main` 创建的分支跟踪 origin/main：在 `push.default=upstream` 下，功能提交会直接落到 main；在 git 默认的 `simple` 下推送被拒，committer 在提交成功后仍返回非零；在 `push.default=matching` 下，裸推送还会把领先 origin 的本地 main 一起推上去。现在以下情况只提交、不推送，打印原因并以 0 退出：分支跟踪不同名分支或本地分支（同时打印显式推送命令）、detached HEAD、HEAD 不在 `refs/heads/` 下，以及仓库没有任何远端。自主 worker（设置了 `CLADE_WORKER_TASK_ID`）从不推送，由启动它的 runner 负责合并或推送。分支名取自完整 ref，与分支同名的 tag 不会再把推送导向 `refs/heads/heads/<name>`。没有 upstream 的分支用 `-u` 推到 `git push` 本身会选的远端（pushRemote，其次 pushDefault，其次分支的 remote，最后 origin）。被 git 拒绝的推送以 3 退出，绝不强推；提交前的拒绝仍以 1 退出。`--no-push` 不变。`tests/test-checks.sh` 用临时 bare 远端以 49 条断言覆盖每种情况，其中 24 条在旧脚本上失败，19 个守卫变异均会让测试变红。

- Workflow 指引现在按阶段设置 `effort`：收集、清点、分类用 `low`，核查单条结论用 `medium`，实现、对抗性评审、裁决和综合保持默认。2026-10-22 的审计发现所有 `agent()` 都继承 xhigh，但缺少同题对比。在本仓库固定快照上用 16 道题（8 道埋错，1 道因歧义剔除）做成对 A/B：xhigh、medium、low 都是 15/15，输出 token 分别只需 xhigh 的 52%（medium）和 29%（low）；只有 xhigh 复现了一个边界反例，所以对抗性评审保持默认。同一实验在 Opus 5.5、medium 下测试了新的 `wf-reader`：同样 15/15，首轮上下文从 95.8k 降到 5.4k token，cache 读取减少 92%。它仍未被采用：在写操作拒绝机制被实际验证之前，只读只是一条指令。数据和方法见 `docs/research/2026-10-23-workflow-effort-and-reader-ab.md`。

- `workflow-scorecard.py` 不再把每次 API 调用重复计约 1.9 次，也不再把单 agent 的构建阶段误判为拖尾。用量改按 `message.id` 去重：输入计一次、输出取最大值、轮次按不同 id 计；输入、缓存读、缓存写、输出分开报告，并按模型给出 `cost_usd`（未知模型给 null，不猜）。在 2026-10-22 审计的 316 次运行上，API 调用从 414,461 更正为 218,629。单 agent 尾巴拆成 `serial`（单 agent 阶段，pipeline() 缩短不了）、`outlived`（真拖尾）和 `idle`：在 259 次并行运行的 368 小时里分别占 35.5% / 17.3% / 1.6%；旧判定称为拖尾的 184 次中有 86 次不再是。同时读取每个 agent 的标签、阶段、结果、模型和 effort。`util` 更名为 `util_vs_peak`。主模式新增 `self_test_sweep()`（六组固定数据），`test_self_tests_can_fire.py` 为它新增 34 个变异。
- `pre-tool-guardian.sh` 现在会在子代理的前台等待可能超过其 5 分钟提示缓存时提醒（只提醒、从不拦截）。审计中 1,459 次缓存失效发生在超过 300 秒的间隔之后，占全部缓存写入的 41%，其中 82.5% 的成本跟在 Bash 的 sleep/轮询/等待之后。仅在钩子输入带 `agent_id`、子代理没有 1 小时缓存、不是 `run_in_background`、有效超时超过 270 秒时才检查；会解析 heredoc、后台任务、嵌套 `bash -c`/`ssh`/`eval`，识别 until/while 轮询、`tail -f`、`watch`、`gh pr checks --watch` 等。在作者机器 224,870 次子代理 Bash 调用中回放 16,043 次：对 1,655 次超过 270 秒的前台调用提醒了 1,313 次，0 次崩溃，0 次改变拒绝/改写结论。87 个守卫每个删掉都会让测试变红。
- 新增精简的工作流只读 agent `wf-reader`（`configs/agents/wf-reader.md`），已发布但尚未采用。审计显示子代理首轮上下文中位数 72.6k token，其中约 54k 是每次重读的 CLAUDE.md 和 skill 清单；这个 agent 两者都不加载（没有 `Skill` 工具，并设 `omitClaudeMd: true`）。只读仅靠指令约束（Bash 不受限），所以在 StructuredOutput 冒烟测试、Bash 限制检查和质量 A/B 通过前，不会有工作流使用它。agent 数量现为 40。
- 两个纠错信号现在度量的是 owner，而不是 agent。`revert-detector.sh` 在子代理（`agent_id`）或派发的 worker 里执行回退时不再记录：作者机器上 2026-09-22 至 10-22 的 220 条隐式回退记录中有 172 条来自 Workflow 子代理自己的运行。`correction-detector.sh` 不再把“对不对”这类附加疑问当作纠正。在 364 条人工标注的 owner 消息（37 条否定）上，精确率从 41% 升到 57%，召回不变（35%）。新增 8 种漏掉的否定说法（不太对、理解错、没懂等）——它们把同一标注集提升到 66%/51%，但这是样本内结果。`session-scorecard.sh` 不再把 `probe` 变异测试算作纠正。
- `configs/CLAUDE.md`（安装为全局 CLAUDE.md）的 Workflow 指引补上了 2026-10-22 审计（作者账号上 316 次运行）在拖尾之外的发现：单 agent 阶段要靠缩短本身（更紧的任务说明、单独的 `effort`、提前返回）；阻塞式等待每次不超过 270 秒或改为脱离，因为子代理缓存只活 5 分钟、41% 的缓存写入发生在更长的间隔之后；脚本按阶段统计 null 并返回 `{incomplete, failed, resume}`；额度到 7 天 ≥ 90% 或 5 小时加预计消耗 ≥ 100% 时推迟或换账号；完整结果写文件、返回不超过 6k 字符；修复轮在脚本内完成（最多 2 轮）；运行进行中用纯文本提问；5 个以上 agent 的长任务先写 3 行启动约定，UI 验证用设备矩阵。通过合并精简原有条目，这个每个会话都加载的文件净增 1,077 字符。
- 配额节奏（`slt`）现在读取当前 profile 自己账号的额度。`claude-usage-watch.py` 原来固定读 `~/.claude` 下的令牌和缓存，所以在 `CLAUDE_CONFIG_DIR` profile 下，状态栏显示的是主账号的额度、还会覆盖主账号的缓存；作者机器上该 profile 自己的缓存自 2026-08-28 起就没更新过。令牌文件、macOS 钥匙串条目和缓存现在按 Claude Code 2.1.283 的规则解析，每个配置目录各有自己的缓存；没有自己读数的 profile 显示为空，不再显示别的账号。新增 10 个测试用例，其中 7 个在旧脚本上失败。

- 按路径加载的规则现在在 shell 访问文件时也会触发。`rule-injector.sh` 原先只挂在
  Edit|Write 上，而代理主要通过 Bash 碰文件：作者最近 40 个主会话 transcript 里
  （正则近似计数），Bash 读取（`cat`/`head`/`tail`/`sed -n`）6,890 次对 Read 484 次，
  Bash 写入 2,738 次对 Edit/Write 373 次。该 hook 现在也挂在 PostToolUse 的 `Bash` matcher 上，取命令里
  执行后仍作为普通文件存在的路径型 token——`cat f`、`sed -i … f`、heredoc 写入——
  相对路径按 hook 输入的 `cwd` 解析。token 从不展开：带 glob 元字符的直接跳过，
  每条命令最多匹配 40 个文件。同一个 hook 里另补两个缺口：向上遍历到项目根的嵌套
  `<dir>/.claude/rules`（glob 相对 `<dir>`，与 Claude Code 自身一致），在 monorepo
  根启动的会话也能拿到子应用的规则；每会话一次的哨兵文件名加入 `agent_id`，因为
  子代理共用父会话的 `session_id`，主线程注入过的规则，子代理此前再也收不到。
  每个规则文件的 glob 每次调用只经一次 awk 编译成两个 ERE：30 个规则文件 × 15 个
  glob × 40 个文件在 bash 5.2 上耗时 0.16 秒（容器里 bash 3.2.57 + busybox 用户态
  0.53 秒），远在 5 秒 hook 超时内。由于一条命令现在可能命中很多规则，hook 把输出
  控制在 Claude Code 的 10,000 字符 `additionalContext` 上限以内（超过后 Claude 只
  看到 2,000 字符预览）：放不下的规则会列出名字、不记为已送达，在下一次匹配访问时
  注入。命令开头 `cd DIR` 之后的相对 token 按 DIR 解析；`node_modules`、`vendor`、
  `third_party`、`site-packages`、`.git` 里的嵌套规则一律不读，并遵守
  `claudeMdExcludes`；一个不可读的规则文件不再让其余规则全部失效；两份副本里相同的
  规则文本只注入一次；命令里的 NUL 也不能再把 session id 挪进哨兵文件路径。
  重叠：当前 Claude Code 在单文件 `cat` 或 `head` 时也会原生加载路径规则，所以在这类
  命令上同一规则可能到达两次，由 TODO.md 里“Retire `rule-injector.sh`”的重新测量来
  定。测试套件最后一节会从 hook 副本里逐个删掉每个防护并要求自身变红，CI 每次都会重跑
  这些变异。
- `/artifact` 不再允许省掉需求里点名要的图。它的出图步骤写着“当文字或查找表更合适时，
  不出图也可以”，没有例外——一份点名要“用例流程图”的需求就这样交出了只有表格、没有图的
  页面。现在需求点名图的类型时，页面必须画出来；如果认为另一种形式更好，就在图旁边论证。
- delivery 控制器不再等待托管 CI。Clade 明确的策略是“完整的本地运行才是门禁，托管
  CI 只是回执”，owner 的常设规则也一样（本地门禁通过就合并），但 `ready`/`merge-plan`
  只要还有任何检查在跑就拒绝，于是每次合并都在轮询。现在以当前 head 的 candidate 证据
  为门禁：仍在运行的检查列在计划的 `pending_checks` 里，不再阻塞；失败的检查依然拒绝；
  GitHub 报告为 `BLOCKED`（必需检查或评审未满足）的 PR 改用 `gh pr merge --auto`，由
  分支保护决定，绝不绕过。`--checks gate` 可恢复等待。create-pr、delivery、merge-pr、
  commit 四个 skill 的说明同步更新；四个控制器测试锁定行为，每个都验证过删掉对应守卫会变红。

- `auto-audit.sh` 不再无上限地撑大 CLAUDE.md。Claude Code 把每个指令文件整份
  加载进每个会话和每个子代理，超过单文件 max(40,000, 窗口 × 0.05 × 每 token 字符数)
  只会警告——200k 上下文模型上就是 40,000 字符。此前没有任何检查：提升让一个项目的
  CLAUDE.md 涨到 127,095 字符、全局的涨到 73,577，那里的一次会话加载了 237k 字符，
  超出 150k 上限。现在会把目标推过 `CLADE_CLAUDE_MD_BUDGET`（默认 40,000 字节）的
  提升被拦下并点名，规则留在 `rules.md` 等 `/audit` 合并——该 skill 新增预算步骤
  （原文先归档、绑定文件的规则改为按路径加载、每条原则一行）。提升的规则插到所属
  小节末尾而不是文件末尾（此前有 27 条全局规则落进了恰好排在最后的小节）；没有
  CLAUDE.md 的项目会保留规则，而不是丢失——旧分支哪里都没写，却照样删了那一行。

- 配额节奏刻度改为双向。`delta = used% − elapsed% × 0.95` 在窗口任意位置都是
  同一个数，但 `+5` 代表的超支程度不是：projected 为 `95 + 500/elapsed%`，走完
  十分之一时是 145%，走完十分之九时是 101%。于是最高档徽章和 >100% 的绿色被
  用在了会提前烧穿窗口的情况上——在 Kimi footer 上实测到：该套餐没有 `limit7d`，
  节奏窗口落到 30 天月窗，9.9% 时间用掉 20.25% 配额、projected 204%、10 月 2 日
  见底还剩 15 天，却显示为最亮绿色的 `◉ +11% (27d)`。projected 超过 125%（配额
  在窗口还剩五分之一时耗尽）后，符号降到 level 0、数字转红，三个面一致——
  `claude-usage-watch.py`（`slt`）、`kimi_usage.py`、`codex_usage.py`。正常用满
  周配额不受影响：93.8% 时间用掉 100%，projected 107%，仍是最高档。

- 面向模型的技能清单从 38,660 字符精简到 33,998，预算分数从 0.06 降到
  0.05（200k 窗口的预算上限为 40,000 字符；实际发送的是清单本身，约
  8.5k token）。最长的描述——frontend-design、两个设计系统 canon、
  localize、radar、codex-orchestrate、outbound、banana 等十余个——保留
  全部 golden-set 触发词（由 `test_routing_eval.py` 门禁保证），只删冗余
  叙述；email 家族新增 `email` hub，六个 `email-*` 子技能与 blog/seo/ads
  家族一样改为 name-only（共 81 个 name-only override）。当前最小可用分数
  为 0.0425；0.05 留有约 6,000 字符余量，约可容纳 15 个新技能。注意：
  Codex 插件只携带 `description`，所以 `test_frontend_design_pipeline.py`
  契约要求的平台词和中文触发词必须留在 frontend-design 的 description
  里，不能只放在 `when_to_use`。

- `ci.yml` 的 Tests 和 Shell Tests 两个 job 拆成七个并行 job（`pytest`、`pytest-hook-guards`、`pytest-self-tests`、`shell-tests`、`shell-tests-ci-local`、`shell-tests-compat`、`shell-tests-sync`），一个检查都没少、也没有重复。run 46194147859（2026-11-28）的 hosted 关键路径是 38.9 分钟，由 Shell Tests 决定；按那次运行各步的耗时推算，拆分后最长的 job `shell-tests-ci-local` 约 12 分钟。这是估算，要等拆分后的 hosted 运行实测。`check-ci-checklist.py` 的 suite 计数现在会把所有以 `shell-tests` 开头的 job 加总，并能读拆分后的新措辞：改写让两处 suite 计数都落到了脚本读取的正则之外，而脚本找不到计数时直接跳过，所以写什么数字都能通过。它的成功提示现在会说核对了几个计数，`test_doc_pinned_gates.py` 在真实仓库上钉住了三个。

### 修复

- `guard-pr-create.py` 不再仅仅因为无法把命令拆成单词就拒绝它。它把 here-document 也当作 shell 单词来读，所以正文里只要有一个撇号，以 `cd` 或 `gh` 开头的命令就读不下去；如果命令里任何地方又出现过 gh、pr、create 这几个词，哪怕彼此毫无关系，也会被拒绝，并提示 "Could not resolve the local gate"。现在只有当命令里确实有 `gh … pr create` 时才拒绝，否则放行。here-document 里的内容也算在内，所以引用了这条命令的正文仍会被拒绝。能读懂的命令以及其他所有错误，处理方式不变。
- `mainline-ci.py` 不再把“某一步先失败、重跑才通过”的 main 记为绿色。同一次运行里如果还有未证明的 lane，`ci-local.py` 给出的结论是 `partial`，并在旁边列出 flaky 步骤；tick 只读结论，于是这样的 main 成了绿色，那一步也没有在任何地方被点名。现在它记为 `flaky`（退出码 3），与没有未证明 lane 时一致；步骤名写进记录（`flaky` 字段），并放在贴出的 commit status 最前面。
  - **由此带来的变化。** 这样的运行不再算作收窄门禁所需的新鲜绿色；窗口内更早的绿色记录仍然算。
  - **重跑与二分。** 红色的 main 重跑时没有失败、但含有 flaky 步骤，现在记为 `flaky`；此前会被当作红色去二分。二分时，flaky 的探测点只有在其 flaky 步骤与 main 上变红的步骤都不同时才算通过：这样，总要跑两次才过的某一步不再掩盖真正的罪魁，时好时坏的破坏也不会被略过。当 main 上的失败写明了步骤时，只有确认时的失败与它有共同的步骤（连同所属 workflow），才会指名罪魁；此前只要绿色之后变红就够了，而当 main 上的失败没有写明步骤时（超时，或关卡不输出 JSON），现在仍然如此。为此记录里也写明失败的步骤（`failed`）。
- `land-pr.py --allow-partial` 不再合并“某一步先失败、重跑才通过”的 head。同一次运行里如果还有未证明的 lane，`ci-local.py` 会记为 `partial`，这个参数此前会接受整份记录，也不提那一步。现在，记录里列出的 flaky 步骤会被点名拒绝（退出码 16），所以 `gate_record.py check --allow-partial` 同样拒绝；fast-run 也会把它退回给 worker，与 FLAKY 门禁一样，不论是否设了 `allow_partial`（此前没有设时，运行会停在未证明的 lane 上，不提这个 flaky 步骤）。`land-pr.py` 以退出码 16 拒绝一份记录后，`fast-run unblock` 现在会重新跑门禁；此前只会拿同一份记录再合并一次。只有未证明的 lane 时，加上这个参数仍可合并。
- `edit-shadow-detector.sh` 不再对带有链接 worktree 的主检出做 Bash 快照。多个会话从那里启动、在各自的 worktree 里工作，`git status` 的前后对比会把别的会话写的文件记到本会话名下，而且每次 Bash 调用都要跑两遍。在一台开着 75 个会话的主机上测了 10 分钟（2026-12-23）：这个 hook 的 `git status` 有 97% 查的是这种检出，hook 共占 0.73 个 CPU 核；在加了本改动的副本里，那里每次 Bash 调用的 hook 开销从 220 毫秒 CPU 降到 70 毫秒。因此，在这种主检出里用 Bash 写的文件不再进入纠错配对的 shadow；`revert-detector.sh` 在那里找不到写入时，`turn_shadow_hits` 和 `repeat` 记为 null，不再记 0 和 false。那里的 `repeat` 只看会话确实写过的同一路径：以前，链接 worktree 里的同名文件会顶替它，让一次没人看到的写入得出 false 或 true。手工删掉的 worktree 留下的条目在 `git worktree prune` 之前仍然算数；`.git` 是文件的检出（submodule、`--separate-git-dir`）不会被跳过。链接 worktree 里的写入、没有链接 worktree 的仓库里的写入，以及 Edit 或 Write 的写入，照旧记录。
- `ci-local.py` 能读写在一行里的 `env:`，如 `env: { GH_TOKEN: "${{ github.token }}", TAG: v1 }`。此前写在步骤上的这种 env 会被悄悄丢掉，于是需要 secret 的步骤看起来没有声明任何 secret，被计划在本机运行；其中的发布工具就会用上本机自己的登录，而 secret 规则正是为了防止这件事。这是 2026-12-23 读运行计划时发现的，目前没有发现哪个这样的步骤真的运行过。现在步骤、job 和 workflow 三级都能读这种写法，引号里的逗号、花括号、冒号和 `#` 也能读对。此前 job 或 workflow 上的一行 env 即使不含 secret 也会让 job 变成未证明。
  - **读不懂的 env 算未证明，它的 job 不运行。** 包括跨多行的映射、别名、没加引号的 `${{ }}`、重复的名字，以及缩进与解析器预期不同的 env 行（此前也会被丢掉）。含有这种 env 的仓库现在会显示 `PARTIAL`，而不是绿色。
  - **`steps:` 下其他读不懂的行也一样。** 此前这些行会被跳过，secret 可能随之丢失。`-` 单独占一行时，下一个步骤会被并进上一个步骤，它的 env 会覆盖上一个步骤的 token；写到第二行的 `run:` 会丢掉那一行。同样处理的还有：写在一行里的步骤（`- { name: …, run: … }`）、后面跟多个空格的短横，以及带标签或锚点的键。加引号的键（`"env":`）现在算作键。
  - **读不懂的 job 行和 workflow 行也一样。** 延续到后面几行的 job 级 `if:` 现在会读完整：此前只看第一行，GitHub 会跳过的 job 可能在本机运行。`on:` 下顶格书写的列表，以及方括号跨多行的列表，现在都会被读作触发条件：此前这样写的 `pull_request_target` workflow 会在本机运行。读不出任何事件的 `on:` 算未证明。
  - 用例和 31 个变异在 `tests/lib/ci-local-flow-env.sh`；`orchestrator/tests/test_ci_local_flow_env_properties.py` 把一行写法的读取结果与 PyYAML 对照。
- `ci-local.py --all --json` 的标准输出现在只有 JSON。此前，列出 `--all` 额外运行的那些平时跳过的 job 的提示先打印在标准输出上，整段输出无法解析，从中读取 verdict 的调用方什么也读不到。提示现在写到标准错误，文本模式也一样；运行哪些 job 没有变化。
- fast-run 不再因为任务合并时代码托管平台返回 5xx 而提前结束运行。一次 502 会让 `land-pr.py` 以 20 退出（git 或 gh 失败），这只有三次合并尝试，间隔 30 和 60 秒；之后任务阻塞，运行结束，依赖它的任务还在等待。现在退出码 19 或 20 的输出若写明一个会自行消失的错误（`HTTP 5xx`、`status code: 5xx`、Bad Gateway、Service Unavailable、Gateway Timeout、Internal Server Error、超时、连接断开、DNS 失败、unexpected EOF），就像被拒绝的合并一样等待，最长 `land_refused_minutes`，其 `land-refused` 事件带 `transient: true`；普通的退出码 20 仍是三次尝试，编号为 502 的拉取请求不会被当成 502。另外，运行结束前会把每个合并已阻塞的拉取请求再读一次：平台在阻塞之后以门禁过的 head 合并了的，会被接受，依赖它的任务照常运行；合并前就阻塞的任务、或在别的 head 上的合并，不会被接受。2026-12-01 来自另一个仓库的报告（502 之后的合并在本轮已放行就绪任务之后才读到，运行停在 15 个中的第 14 个）是 #345 修好的顺序问题；这里修的是同一个 502 还能让运行提前结束的另外两种情况。两个自测场景和 `orchestrator/tests/can_fire/fast_run.py` 里的五个变异固定了它；只跑了离线模拟，没有在真实平台的 502 上验证。
- 配额节奏（`slt`）在同一个 profile 内重新登录另一个账号后，不再显示上一个账号的额度。`claude-usage-watch.py` 每个配置目录只有一份缓存，且只检查它的时间，所以最多 5 分钟内（API 不可用时最多到过期兜底的期限）状态栏，以及读取同一文件的 `check-workflow-script.py` 启动门禁，看到的都是旧账号的读数。缓存现在记录 `_account`：取 `oauthAccount` 的 `sha256(accountUuid + "\0" + organizationUuid)` 前 16 位十六进制，从 Claude Code 2.1.331 保存它的位置读取：旧版文件 `<config dir>/.config.json` 存在时读它，否则读 `CLAUDE_CONFIG_DIR` 或 `$HOME` 下的 `.claude.json`（所以主账号的在 `~/.claude.json`）。原始 id 和邮箱都不写入；也不使用 access token，因为它会轮换。账号已知时，`_account` 不同或缺失（旧格式，只丢弃一次）的缓存会被删除而不是跳过，这样无法拉取的刷新不会给门禁留下可报警的读数。读不到账号时，缓存仍只按时间判断，与以前相同。新增九个测试用例，在临时 `HOME` 和配置目录下运行。
- 停止完整性检查现在会把一种停下送回一次：用户此前已经把一整批工作交出来（按推荐的来、全部处理、"go with your recommendation"、"do all of them"），而这一轮结尾却在问要不要继续、下一项做哪个、批准这批工作里一个可撤销的步骤（改文件、提交、部署到 dev 或内网、合并自己检查已通过的 PR），或者把某个同事说成审批人。此前任何向用户提的问题都算正确的停下，所以这些停下全被放行；相同的教训在八个仓库的记忆里反复出现，而反对它的文字规则早就有了。整批授权从不覆盖不可逆的步骤、生产或公开发布、删除数据、凭据、花钱或给人发消息：这类问题仍然是正确的停下；没有事先整批授权时问同样的问题也一样。十月那次修复的宽松保持不变：最多送回一次（`stop_hook_active`），并且 "If unsure, it is MET."。`tests/evals/stop_completeness_eval.py` 现在支持多轮用例（`history`），新增 16 个。在默认评估模型 Haiku 4.5 上测得：旧 prompt 对整批授权后的停下 15 次判断全部放行，新 prompt 0 次，3 轮共 84/84 正确；评审复跑加了 5 个边界用例、2 轮，得到 64/66，两次错判都偏向放行。尚未在真实会话中观察。
- Clade 的 `/ship` 在 Claude Code 2.1.334 下重新可以加载。该版本自带一个内置 `/ship`（技能 id `ship-local`），并拒绝加载同名的用户技能：每次会话启动都提示 `Not loaded: your /ship`，release 切版无法使用。`install.sh` 现在把 `"ship-local": "off"` 合并进 `skillOverrides`，只关闭内置 `/ship`，内置的 `/steward` 保持开启；Claude Code 提示的另一种做法 `CLAUDE_CODE_DISABLE_SHIP=1` 会把两个都关掉。这个值来自 `configs/settings-skill-overrides.json`：`regen-skill-overrides.py` 在 `configs/skills/ship` 存在时写入该键，并拒绝名为 `steward` 或 `ship-local` 的技能，因为二进制同样会拦截它们，且没有覆盖项能救回。和以前一样，你自己设置的值优先。`check-skill-listing.py` 现在只把 `name-only` 条目计为 name-only 覆盖。`tests/test-install.sh` 在全新安装和升级后都检查该键，`orchestrator/tests/test_skill_overrides.py` 固定生成器行为；两者在本次改动之前的代码上都会失败。运行 `./install.sh` 之后需重启 Claude Code。
- `mainline-ci.py` 只在二分停下的那一对提交能复现时才认定罪魁：它把罪魁之前的提交和罪魁本身背靠背再跑一次门禁，前者必须绿、后者必须红。此前，树之外的故障（比如一次失败的下载）会被算到某个合并头上：持续到二分结束的故障会指认上一次绿之后的第一个合并；在探测之前就结束的故障会指认 head 合并，而它的红判定来自故障结束之前。每次二分因此多跑两次门禁。红的 head 若正是上次绿的那个提交本身（main 可能被移回到它），现在会如实报告；此前它被报成“探测预算用完、还剩 0 个提交”。
- fast-run 不再把自己当成它在 scope 里启动的 worker 来测量。scoped 任务的 pid 是 `systemd-run --scope` 的，它先待在调度器自己的 cgroup 里，运行 worker 之前才把自己移进任务的 scope。`job_usage()` 会把读到的第一个以 `.scope` 结尾的路径当作任务的。用 `--no-systemd` 从终端启动的调度器本身就在一个 `.scope` 里（终端或 tmux 会话），所以在移动之前读一次就会记下这个路径：此后卡住检测读到的是调度器的 CPU 时间而不是 worker 的，准入为下一个同类任务估算内存时用的峰值也成了调度器的。在 `systemd --user` 下（正常路径），调度器的 cgroup 以 `.service` 结尾，会被忽略。2026-12-01 读代码时发现；目前没有已知的运行碰到过。现在只有当 scoped 任务的 cgroup 与调度器自己的不同时才会被采用，不管两者叫什么名字。自测在任何 Linux 上用一个 pid 就是它自己的任务记录来检查这一点，另有一个变异必须让它变红。
- fast-run 的红基线检查在合并、被杀和 unblock 之后都站得住了。2026-12-01 对它的一次审查找出六个缺口，这里修了五个；第六个——任务失败的步骤只是基线失败步骤的真子集时要不要也挂起——留在 `TODO.md` 等负责人决定。(1) `fast-run.py unblock` 会拒绝一个因合并而转去复查的挂起任务，尽管调度器本来会接受它：自测直接写命令文件，绕过了 CLI 的检查，现在改为经过它。(2) 在仍然失败其步骤的新 tip 上复查的任务，仍挂在基线已经越过的那个提交上，于是它的原因和 `blockers.md` 写的都是那个旧提交；挂起后直接进入复查的任务则从未被报告。现在它挂在仍然失败的最新 tip 上，这个 tip 沿用之前的报告，或者只报告一次。(3) 合并后拉取基线失败从不重试，挂起的任务只能等下一次合并，没有合并就一直等下去。现在会重试，从 `backoff_seconds` 开始退避直到 `backoff_cap_seconds`，共 8 次（默认设置下约 20 分钟），期间运行不会结束。(4) 配置的门禁命令被外部杀掉时——被信号杀（OOM killer 的：退出码 137）或连同整个进程组被杀（没有退出状态）——会被读成基线在“门禁命令”上失败，于是每个门禁失败的任务都被挂在一个没人真正测过的基线后面。现在两种情况都算未知，任务像基线门禁超时那样被送回。(5) 对携带复查基线门禁的那个任务执行 unblock，要等那个门禁结束，最长 `gate_timeout_minutes`。现在这个门禁转给等同一个 tip 的另一个任务继续跑，没有这样的任务就停掉它；unblock 立即生效，或在停止完成后生效。五个自测场景和 19 个变异钉住这些修复，自测里的 unblock 现在也走和负责人相同的检查。
- 只要还有任务的依赖已全部合入、自己却仍在等待，fast-run 就不会再结束这次 run。每次合并前，调度器都会先读一遍 PR，forge 已经合入的就直接接受为已合入。但这次读取发生在本轮放行就绪任务之后，而一轮结束时只要没有任何活动的任务，run 就会结束，所以只在这里看到的合入，它的下游任务从来没有启动过。2026-12-01 在一个私有仓库里，`gh pr merge` 返回 502 Bad Gateway，forge 却仍然把这个 PR 合入了；之后的六次合并都被拒绝，再下一次读取才发现它已合入，run 随即结束：15 个任务合入 14 个，第 15 个的五个依赖全部已合入，它却还在等待。现在每一轮在合并之后会再放行一次就绪任务，所以一轮里任何位置看到的合入，都会在 run 能结束之前把它的下游任务排进队列。一个自测场景（其中假的 land 先合入、再以 18 退出）和 `orchestrator/tests/can_fire/fast_run.py` 里的一个变异固定了这一行为。
- fast-run 不再因为一个翻倍等待的计数超过 1,024 而崩溃。有三处等待按 `base * 2 ** (n - 1)` 计算：worker 异常退出后的等待、被限流的运行时的休息，以及 forge 拒绝合并（land-pr 退出码 18）之后再次合并前的等待。计数超过 1,024 后，这个整数无法再转换成浮点数，这一行就抛出 `OverflowError`。调度器记下一次崩溃后退出；每次重启后，下一次拒绝又抛出同样的错误，直到 30 分钟内五次非正常退出，运行被标记为 crash-looping，其中所有任务都停下。只有被拒绝的合并可能走到这一步，而且必须改过默认设置：`land_refused_minutes` 设成一整天（1440，它的上限），同时 `backoff_cap_seconds` 设成一分钟左右或更短，拒绝次数就会超过 1,024。异常退出走不到：它的计数不会超过任务的启动次数，而任务启动到 3 × `max_attempts` 次（最多 60）就会被判为失败。限流的运行时需要在两次正常退出之间被限流超过 1,024 次，而它的休息时间到达一小时上限后，每小时最多启动一轮。这是 2026-12-01 读代码时发现的，还没有哪次运行碰到过。现在三处等待都调用同一个 `backoff()`，它把指数限制在 64：到这里，设置允许的任何 base 都已经超过设置允许的任何上限。self-test 用 5,000 的计数分别驱动这三处，`orchestrator/tests/can_fire/fast_run.py` 新增 4 个变异：去掉 helper 里的限制，以及让每一处重新自己翻倍。
- fast-run 的 `--self-test` 不再给运行它的主机计时，所以调度器本身没问题时，不会再因为机器忙而让门禁变红。2026-12-01，一个 fast-run 任务的门禁在 `test_self_tests_can_fire.py` 里变红，红的是两个计的是主机快慢、不是调度器行为的检查，而且在没有改动的 base 上也一样失败。卡死场景要求在 8 秒墙钟时间内跑完两次尝试、verify、门禁和合并，实际用了 14.3 秒。重启场景的 worker 只活 1.5 秒，重启后的调度器起来之前它就已经结束，没有东西可以接管。负载更高时，又有五个场景的同类检查失败：三个场景里 15 秒的运行上限；一个带 scope 的 `sleep 1`，可能在读到它的 cgroup 之前就结束；还有从场景结束时算起的限流冷却。到每核 5 的负载时，其余场景用的 45 秒上限也让正确的运行失败了。现在卡死场景只看停止原因：如果先到的是超时，停止原因会写成超时。重启场景的 worker 会一直等（新的 `hold:N` 假 agent），直到重启后的调度器跑完一轮。带 scope 的 job 会一直运行到读出它的 cgroup 为止，冷却从调度器看到限流的时刻算起。每次运行的上限现在只用来抓卡死：45 秒，负载超过每核 2 时最多拉长到 3 倍（`hang_guard`），仍在变异测试给每次 self-test 的 180 秒之内。在一台 32 核、负载每核 5.3 到 5.7 的主机上同时跑八个 self-test，base 八次全红，这个改动八次全绿。`orchestrator/tests/can_fire/fast_run.py` 新增 1 个变异（冷却只给 1 秒），它会让新的冷却检查变红。
- `~/.kimi-code` 里没有 `config.toml` 时，`install.sh` 不再在最后的汇总处以状态 2 退出。汇总用 `grep -c` 数那个文件里接好的 Clade hook，文件不存在时 `grep -c` 退出 2；在 `set -e` 下，安装程序就在汇总这一行结束，而此时所有东西都已装好：安装是完整的，却报告失败。发现于一台 `~/.kimi-code` 里没有 `config.toml` 的主机。现在那里的计数读作 0。`tests/test-install.sh` 在一个只有空 `~/.kimi-code` 的 `HOME` 里安装，检查退出状态和汇总行。它的 Kimi 用例移到了它 source 的 `tests/lib/install-kimi.sh`，因为这个套件已到 1500 行上限。
- Kimi 和 Codex 的 hook 适配器不再让一根关闭的管道决定 hook 的结果。两者都在 `set -o pipefail` 下以 `printf … | hook` 运行被包装的 hook，所以 hook 不读 stdin 就作答时，`printf` 是在往一根已关闭的管道里写；输入大于管道缓冲区（例如一次 256 KiB 的 Write）时，`printf` 每次都会收到 SIGPIPE：适配器把这个 141 当成 hook 失败，按失败放行，丢掉了 hook 已经打印的 deny。现在两者都取被包装 hook 自己的退出码。适配器自己退出时也有同样的问题：被包装的 hook 不存在或没有 `jq` 时，它不读输入就放行退出，写入方同样可能收到 SIGPIPE：`tests/test-kimi-hooks.sh` 的一个用例在一次门禁里得到 141 而不是 0，重跑才通过；在高负载机器上，两字节的输入 400 次中出现 1 次。现在两个适配器都会先读完整个输入再退出。两个测试套件都改用大于任何管道缓冲区的输入，旧代码每次都会失败，而不是偶尔失败；每个适配器各有四个变异会变红。
- `ci-local.py` 给部分克隆（partial clone）的 job 副本带上原克隆的 promisor 设置。多个 job 同时跑时，每个 job 在检出目录的一个 `git clone --shared` 副本里运行，副本只共享检出目录已有的对象。无 blob 克隆（`--filter=blob:none`）只持有它检出的那个提交的 blob，读到别的对象时再从 promisor 远端取；副本没有带上这些设置，把这类对象当成缺失，所以读历史的 job 在副本里失败，在检出目录里却通过。2026-11-30 在一个私有仓库的无 blob 克隆上跑门禁时发现。`snapshot_checkout` 现在把 `remote.<name>.promisor`、`remote.<name>.partialclonefilter` 和旧式的 `extensions.partialclone` 复制进副本：job 读到的对象取进副本自己的对象库，检出目录保持原样。`tests/test-ci-local-parallel.sh` 用一个本地远端的无 blob 克隆把两种写法都跑一遍，带三个变异。
- `ci-local.py` 按 YAML 的折叠规则执行 `run: >` 块。解析器原来只收集 `|` 块，把 `run: >-` 读成普通值 `>-`。对 bash 来说这是把输出重定向到名为 `-` 的文件，退出码为 0：每个折叠写法的步骤都瞬间“通过”而根本没跑，阻止密钥或 `sudo` 在本机运行的检查也从未看到块里的内容。2026-11-30，一个私有仓库的 Android 门禁在托管 CI 上自 2026-09-16 起每次都红，本地却在 1.3 秒内读成绿；手动运行同一步骤要五分钟，并且 lint 失败。现在由 `ci_local_runner.block_text()` 对两种块统一去缩进，并按 YAML 规范折叠 `>`：两行之间的换行变成一个空格，空行保留为换行，缩进更深的行保留前后的换行。`tests/lib/ci-local-folded.sh` 通过一个 workflow 运行失败的、含密钥的和多行的折叠步骤，配四个变异；`orchestrator/tests/test_ci_local_block_properties.py` 在生成的块上与 PyYAML 对照，配八个变异。
- `ci-local.py` 给 job 的 Python 就是它的 `actions/setup-python` 指定的那个。此前它用运行自己的解释器建一个 venv 代替这个 action，不管 `python-version` 写的是什么，所以所有这样的 job 都跑在同一个 Python 上。2026-11-30，一台 3.12 的主机给一个私有仓库跑门禁，其中两个 job 要求 3.11：有个包声明了 `requires-python <3.12`，安装失败，门禁因为主机而不是代码变红。现在小版本号（`3.11`、`3.11.9`、`3.11.x`）会在 `PATH` 上找 `python3.11`，用它在默认 venv 旁边另建一个 venv。其他写法（`3.x`、范围、表达式）仍用运行中的解释器。主机上没有对应的 Python 时，job 照旧跑在运行中的解释器上，JSON 在 `other_python` 下列出这个 job 和它要求的版本。结论不变。
- `committer` 在 merge、cherry-pick、revert、rebase 或 `git am` 停下时保留索引。它原来在暂存点名的文件之前先重置索引，所以用它完成的合并只提交了点名的文件，git 却照样生成有两个父提交的合并提交：对方带来的改动全被静默丢掉，`git merge-tree` 和全绿的门禁都看不出来。2026-11-30，一次把 `main` 合进功能分支的合并就是这样提交的，保留了分支这一侧的每个文件，这个分支合并后会回退它合进来的那个 PR。现在只要 `MERGE_HEAD`、`CHERRY_PICK_HEAD`、`REVERT_HEAD` 或 `REBASE_HEAD` 存在，或 `git am` 停下（它不设这四个引用），committer 就把点名的文件加到该操作已暂存的索引上并打印说明；仍有未解决的路径时由 git 拒绝提交；pre-commit 门禁失败时索引保持原样。`tests/test-checks.sh` 让五种操作各停在一个冲突上：七个用例（旧 committer 上七个全部失败），另有七个变异和一个对照。
- fast-run 不再把同一个提交测两遍。verify、门禁或合并失败后，如果 worker 没有新的提交，head 还是发现失败的那一个，调度器却会对它再跑 verify、再跑门禁、再尝试合并，最多重复到 `max_attempts` 次。2026-11-30 在一个私有仓库里，门禁因为一个在 base 上也失败的 UI 测试变红；worker 判断正确，没有改代码，调度器却在同一个 head 上又跑了一遍任务的 verify，接下来还会再跑一遍门禁，而那次 run 里已经跑过门禁的两个任务分别用了 15 和 18 分钟。现在 worker 以 0 退出却没有新提交时，任务直接 blocked，原因就是 worker 的报告；worker 崩溃或被停掉时，带着同样的失败回去重做，不跑 verify 和门禁；`unblock` 可以让同一个提交再跑一次。不能稳定复现的失败也不会再靠同一个提交重跑一次来通过：重跑才通过算 flaky，而 fast-run 本来就把 FLAKY 的门禁打回去。重试时的任务说明也写明了这一点，并要求 worker 在失败不是自己的改动造成时，用 `BLOCKED:` 报告并附上证据。`--self-test` 新增一个场景，`orchestrator/tests/can_fire/fast_run.py` 新增 7 个变异，每一个都必须让它变红。
- `fast-run.py --self-test` 在内存不足的主机上不再失败。有一个场景里 `unblock` 会起一个真的守护进程，它量的是所在主机，而自测里其他调度器量的都是一台固定主机。verify 任务按 4 GiB 估算，gate 按 8 GiB 估算，所以在 4 GiB 的 cgroup 上限下（`systemd-run -p MemoryMax=4G`），这个场景的 verify 一直起不来，2026-11-30 在三台 Linux 主机上自测都只过了 24 项中的 23 项；可用内存不到 8 GiB 的主机也会同样卡住 gate。守护进程现在从 `CLADE_FAST_RUN_FIXED_HOST` 读取固定主机，这是一个 JSON 对象，设置时日志里会写明；自测会设置它，场景也会检查守护进程的状态里显示的就是这台主机。自测计划里为同一个守护进程把 `max_load_per_cpu` 调到 1000 的设置也去掉了。`orchestrator/tests/can_fire/fast_run.py` 新增第 44 个变异，让守护进程忽略固定主机，自测必须因此变红。
- `ci-local.py` 为失败步骤写的记录，现在会在末尾附上 40 行尾巴之上看起来像失败的行。这样即使某个套件的失败用例远在汇总行之上，也不会丢失。2026-11-29 的一次 gate 记下了 `tests/test-hooks.sh` 的 `1 FAILED / 176 passed`，而唯一那行 ✗ 在保留的 40 行之外；fast-run 交给 worker 的也只有这段尾巴的末尾，所以无论读记录的人还是 worker，都看不出是哪个用例失败了。以 shell 套件（✗）、Jest（✕）或 node 测试运行器（✖）标在失败用例前的符号开头，或以 FAIL、FAILED、`not ok`、`--- FAIL` 开头，或含有 `AssertionError` 或 traceback 的行算作失败行；✗ 下面那行 `→` 详情一并带上。颜色代码会去掉，每行截到 160 个字符，最多显示 10 行，其余只计数，这样能放进 fast-run 引用的 30 行、2,500 个字符之内。新增用例在 `tests/lib/ci-local-failure-lines.sh` 里，对旧代码会失败；它们的 13 个变异（每个守卫一个、每种模式一个）都会让 `tests/test-ci-local.sh` 变红。`orchestrator/tests/test_ci_local_tail_properties.py` 里有一个 Hypothesis 性质测试，用逐行标好的生成输出检查不该发生的事：保留的行绝不改动，附加块只列出它们之上的失败行。它在旧代码里能找到反例，在新代码里找不到；文件里保留的 15 个变异各自都能让它找到反例。

- 主机繁忙时，`fast-run.py --self-test` 的 `slots_cap_the_width` 不会再把一个正确的 dispatcher 判为失败。这个场景用两个槽位跑四个任务，每个假 worker 最多等 10 秒，直到有第二个 worker 同时在运行。它原来要求四个 worker 都等到同伴。可是后启动的 worker 只有在启动时还有别的 worker 在运行，才等得到同伴，而这取决于其他 worker 什么时候结束，与 dispatcher 无关。在 32 核主机负载 91 时的一次本地 gate 里，前两个 worker 在不同的 tick 结束，最后一个启动时只剩它自己，于是 self-test 先失败一次、重跑通过，gate 读作 FLAKY。现在只要求有两个 worker 互相等到。为了说明旧检查是错的，而不只是严格：在两个版本的副本里跑一个最后一个任务依赖前一个任务的计划，这样最后一个任务必然单独运行。旧检查 3 次里 3 次把正确的 dispatcher 判为失败，新检查 3 次里 3 次通过。对槽位上限的两项检查保持不变：dispatcher 自己的计数里最多 2 个 worker，同时存活的假 worker 最多 2 个。

- 把旧的 mkdir 锁换回去后，`tests/test-tmux-dispatch.sh` 不会再碰巧通过。worker 只在读取并改写任务计数器时持有锁，前后只有几毫秒。所以这个会输掉竞态的 mkdir 放进两个 worker 时，只有两者恰好都在这几毫秒内读计数器，任务才会执行两遍：在 32 核主机负载约 100 时，这个变异 30 次运行中有 1 次让套件保持绿色，一次本地 gate 因此读作 FLAKY。现在在没有 `flock` 的用例里，读一次计数器要花半秒，比这个 mkdir 放进第二个 worker 的 0.2 秒窗口更长；该用例的任务数也从 24 个减到 8 个。在负载 97 到 132 下，这个变异 50 次运行中 50 次让套件变红，真实的锁 20 次运行中 20 次通过。整个套件多花约 20 秒。该用例还要求每次领取任务都经过这个慢速读取；新增的一个变异改用 `read` 内建命令读计数器，会让这条检查变红。

- `tests/test-tmux-dispatch.sh` 结束后不会再留下仍在运行的进程。worker 在一个子 shell 里领取任务，这个子 shell 是单独的进程；当某个 worker 到上限时还在运行，套件只杀掉了 worker 本身。它的子 shell 被重新挂到别的父进程下，一直在锁上空转：沙箱删掉以后，那里的锁再也拿不到。永不释放锁的那个变异每次都会撞上这个上限，所以套件每跑一次就留下 3 到 4 个这样的进程：2026-11-28 一台主机上积了 67 个，最老的已有五个小时，每个占 5% 到 9% 的 CPU。现在套件会杀掉命令行里带有该 worker 脚本路径的所有进程；匹配从沙箱自己的目录名开始，TMPDIR 不会进入这个模式。新增一个用例，启动四个永不结束的 worker，要求最后什么都不剩；一个变异从套件副本里去掉这一步清理，会让该用例变红，副本上另有一个 no-op 对照。2026-11-28 实测：跑完后 Linux 和 macOS（bash 3.2）上都剩 0 个进程，修复前分别是 4 个和 3 个。整个套件多花约 24 秒。

- `test_fast_run_dispatcher_runs_from_the_plugin_without_a_clade_install` 在没有任何 agent CLI 的 runner 上也能通过。它运行 Codex 插件打包的 `fast-run.py validate`；一个计划如果没有任何已安装的 runtime 能跑，validate 会拒绝。这个测试把自己运行时的 PATH 原样交给了 validate：在装了 `claude`、`codex` 或 `kimi` 的主机上，这个 PATH 能找到其中一个，所以本机每次 gate 都通过；hosted runner 上三个都没有，从 #323 的 head 起，每次 push 的 `Tests` job 都失败。现在 validate 用一个单独的 PATH，里面只有 `git` 和一个替身 `claude`，测试要求它找到的正是这个替身，且没有别的 runtime。2026-11-29 在 Linux 上实测：在去掉所有 agent CLI 的 PATH 下，旧测试以 runner 上的同一条信息失败（退出码 2，“no worker runtime is installed with a slot”），新测试通过；在主机原来的 PATH 下新测试也通过。新测试的两个变异在装了三个 CLI 的主机上都会失败：一个去掉替身；另一个把主机的 PATH 加回去，这时 validate 还会找到主机上的 codex 和 kimi。

- `land-pr.py` 不再凭 `ci-local.py --job` 的记录合并。这种运行只跑它点名的 job，而记录里不写漏掉了哪些：只跑了本仓库 10 个 job 中 1 个（7.7 秒）的记录，读起来就是这个 head 的绿色 gate，`land-pr.py` 照样接受。现在记录带上 `left_out`：普通运行会跑、或会报为 unproven，却被 `--job` 去掉的每个 job；普通运行本来就跳过、结果仍然算绿的 job（比如别的平台的）不列入。文本摘要里也会列出这些 job。`land-pr.py` 遇到漏了 job 的记录，以退出码 16 拒绝，除非传了 `--allow-narrowed`，并且 `mainline-ci.py status` 显示 main 在窗口期内是绿的：这是“先合并、后测试”规则允许缩小 presubmit 范围的唯一条件。为此，Codex 插件的 merge-pr skill 现在把 `mainline-ci.py` 打包在 `land-pr.py` 旁边。对旧脚本，新的 land-pr 用例失败（缩小范围的记录照样合并），`test-ci-local.sh` 新增的用例也失败；这些用例和记录的其他字段一起放在 `tests/lib/ci-local-record.sh`。去掉拒绝、新鲜度检查、这个字段、其中的 unproven job、摘要行，或对格式不对的字段按失败处理，任何一项的变异都会让对应套件变红。

- `ensure-dev-server.sh` 现在能在 Mac 上启动 dev server。它原来通过 `setsid` 启动服务器，而 `setsid` 由 util-linux 提供，macOS 上没有。所以从这个脚本加入（2026-07-06）起，它在 Mac 上从没启动过服务器：每次冷启动都要等 30 秒，然后报 `STATUS=unreachable`。现在没有 `setsid` 时，脚本通过 macOS 自带的 perl 做同样的 setsid(2) 调用；两者都没有时，就在调用方的会话里启动服务器。`tests/test-ensure-dev-server.sh` 先隐藏 `setsid`，再把 `perl` 也隐藏，两种情况都要求服务器启动。对旧脚本，新增的 5 个用例全部失败；去掉 perl 这条后备路径后，检查服务器自成进程组的那个用例失败。这个套件现在也能在 Mac 上运行：macOS 也没有 `timeout(1)`，所以它的用例改由新增的 `tests/lib/with-timeout.sh` 中的 `with_timeout` 限时；它手动启动的那个服务器也不再经过 `setsid`。另外，它的清理步骤现在真的按端口结束玩具服务器；#317 为此加的清理从没结束过任何一个：`toy_project` 在 `$(...)` 这个子 shell 里记录端口，所以清理读到的列表一直是空的。没有 `setsid` 时启动的服务器不自成进程组，按进程组结束时会漏掉它的子进程。修复前，套件里没有 `setsid` 的那个用例会留下 2 个进程，修复后一个都不留。
- `run-tasks-parallel.sh` 在每次 `git worktree add` 前后持有的那把本次运行独有的锁（#308），现在是一个以 O_EXCL 方式创建的文件（bash noclobber），而不是 `mkdir`。uutils 0.11.0 之前，`mkdir` 在创建目录的竞态中落败时仍然以 0 退出（uutils #13970），而 0.10.0 正是托管 runner 所用的 Ubuntu 26.04 镜像里默认的 `mkdir`。所以两个任务可能同时拿到这把锁、同时 add。#315 和 #316 的最终 head 在托管 CI 上运行时，`tests/test-worktree-env.sh` 都这样失败过；GNU 和 BSD 的 `mkdir` 不会这样输掉竞态。没有 `flock` 时用的三把后备锁原来也都是 `mkdir`，现在改用同样的锁：`run-tasks-parallel.sh` 的进度文件、`tmux-dispatch.sh` 各 worker 的任务计数器，以及 `ensure-dev-server.sh`。`tests/lib/lock-fixtures.sh` 为测试套件提供一个会这样输掉竞态的 `mkdir`，以及一个去掉某个命令的 PATH：
  - `tests/test-worktree-env.sh` 检查任意两个 add 不重叠，这条检查现在在任何主机上都能抓到旧锁：3 次运行中 3 次三个任务同时持有锁。换成新锁后 3 次全部通过。
  - `tests/test-ensure-dev-server.sh` 在隐藏 `flock` 的情况下再跑一遍四个调用方的竞态：旧的后备锁让四个调用方都启动了服务器，新锁只让一个启动。它的清理步骤现在按端口结束所有玩具服务器，因为锁失效时启动的服务器不一定记录在状态文件里。
  - 新增 `tests/test-tmux-dispatch.sh`：用脚本里的模板同时跑四个 `tmux-dispatch.sh` worker，分别在有和没有 `flock` 的情况下运行，要求每个任务恰好执行一次。旧的后备锁 6 次运行中 6 次都把任务执行了两遍。在脚本副本里换回旧锁，或去掉释放锁的那一步，都会让套件变红；不改变行为的对照保持绿色。
- `run-tasks-parallel.sh` 不再因为同一批的兄弟任务而丢任务。各任务同时创建自己的 worktree，git 在这一步有两个竞态。`git worktree add` 会读取所有其他 worktree 的记录，读到兄弟任务的 add 还没写完的记录时就会失败（`fatal: failed to read .git/worktrees/task-2/commondir: Success`）。每个任务开始时跑的 `git worktree prune`，则会删掉 add 已经建好、但还没加锁的记录。丢掉的任务报 "Could not create worktree"，白白用掉它的目标项被搁置前仅有的三次尝试之一。2026-11-27 实测，8 到 16 份 `tests/test-loop-goal.sh` 钉在一到两个核上：
  - 修复前 56 次失败 3 次；
  - 只挪走 prune 时 288 次失败 10 次，可见单挪 prune 修不好这个测试；从失败运行里抓到的唯一一条 git 报错是 add 与 add 的竞态。托管 CI 也这样失败过一次："its landing sibling keeps running every iteration (got 3)"；
  - 单核上两个 prune 和 add 竞争，200 次 add 失败 3 次。

  现在创建 worktree 时持有一把本次运行独有的锁，并且 runner 在所有任务启动前只 prune 一次。add 失败时会打印 git 自己的报错，原来那条报错被丢进了 /dev/null。`tests/test-worktree-env.sh` 通过一个 git 包装脚本检查：任意两个 add 不会重叠，一次运行只 prune 一次、且在第一个 add 之前，失败行带上了 git 的报错；新检查中有四项在旧 runner 上会失败。
- `uninstall.sh` 原地改写 `~/.claude/settings.json` 和 shell rc 文件，保留文件权限和符号链接（#304）。原来它经由固定路径 `/tmp/claude-settings-clean.json` 再 `mv` 写回 `settings.json`：0600 的文件会变成 0644，链接会变成普通文件；jq 解析不了的 `settings.json` 会让整个卸载在 Codex、Kimi 和别名步骤之前退出。别名块用的是 `sed -i`，BSD sed 不接受这种写法，所以在 macOS 上卸载也会中断。现在每处改写都先写到目标旁边的 `mktemp` 文件，再通过原文件写回；改写不了的文件会被点名，卸载继续执行。`tests/test-uninstall.sh` 在临时 HOME 下运行真实脚本。
- `ci-local.py` 不再运行为一次性 runner 写的、会改动所在机器的步骤。2026-11-25，在一个 test job 以 "Free up disk space" 步骤开头的仓库里运行 `ci-local.py --json --job test`，它以 root 执行了该步骤的 `sudo rm -rf /usr/share/dotnet /opt/ghc …` 和 `docker image prune -a -f`；那台主机有免密 sudo，prune 删掉了它 316 GB 的 Docker 镜像。含有任何形式的 `sudo`、`docker system/image/builder/buildx/volume/container/network prune`、删除全部镜像的 `docker rmi` 或 `image rm`（`-a`、来自 `$(docker images)` 或 xargs 的名字）、对绝对路径、`~` 或 `$HOME`（checkout 与 `$RUNNER_TEMP` 之外）的 `rm`、`apt-get remove/purge/autoremove` 或 `dpkg --purge` 的步骤，现在是 **skipped-unsafe**。只做主机安装或清理的步骤不影响结果；含有这类命令的 gate 步骤是未证明的 lane（摘要 `PARTIAL`，JSON `unproven`）。摘要会点名每个跳过的步骤，JSON 把它们列在 `skipped_unsafe` 下，`--allow-host-mutation` 在一次性 VM 上运行它们。扫描由 `ci_local_runner.py` 里一个识别引号的 shell 词法器完成，会读 `$( )`、反引号、`bash -c` 和 `eval` 的内部。本仓库自己的 shellcheck 安装拆成了单独的步骤，其后的 gate 在缺少 shellcheck 时失败而不是跳过。`tests/lib/ci-local-host-mutation.sh` 在记录调用的 `sudo`/`docker`/`apt-get` shim 后运行事故中的 workflow，对 22 个脚本分类，并新增 18 个变异，每个在去掉对应防护后都会变红。
- `/batch-tasks` 的 worker 不再推送（#269）。`/batch-tasks` 在用户自己的 checkout 里跑串行 runner `run-tasks.sh`，而它从未导出 `CLADE_WORKER_TASK_ID`。于是 `committer` 把每个 worker 提交都当成交互式提交，推送到同名上游分支；correction 和 revert 两个检测器还把 worker 的任务说明当成主人亲手输入的消息记了下来。现在每个串行 worker 都以 `batch-<ts>-<n>` 运行（调用方自带 id 时沿用，比如 `loop-runner.sh` 传入的 `loop-iter<N>`），提交留在本地，由调用方决定是否推送。`run-tasks-parallel.sh` 同时修了两处：一组里的第二个任务不再继承第一个任务的 id；合并失败后的串行重跑也按 worker 身份运行。
- `/loop` 不再推送（#270）。清扫残余改动的 `node_commit_changes` 改用 `committer --no-push` 提交，语法修复器以 loop worker 身份（`loop-iter<N>-fix`）提交。以前清扫不在任何 worker 里运行，committer 会把它连同本轮所有 worker 提交一起推送。git 拒绝推送时，committer 在提交成功之后以 3 退出，loop 却把这一轮记为 `commit_failed`，日志还说改动没有提交。现在 committer 非零退出时，警告会写明 HEAD 有没有前移。
- commit-archaeology 的刷新锁总能回收（#271）。锁里没有可用的 PID 时（调用方在 `mkdir` 和写 PID 之间被杀，或者写到一半被杀），锁永远不会被回收，那个仓库的 lessons 也就不再刷新。现在它和 PID 已失效的锁一样，过 30 s 宽限期后回收。后台刷新扫描也有了上限：超过 `COMMIT_ARCH_SCAN_TIMEOUT` 秒（默认 600；实测最慢的一次全量扫描是 109 s），看门狗会杀掉它的进程组并释放锁，下一个会话再重试。宽限期由 `COMMIT_ARCH_LOCK_GRACE` 设置。两个设置都只接受 1 到 999999999，其他值一律按默认值处理。
- `sync-push.sh` 遇到收不了尾的 `merge -X ours` 会中止合并（#272）。修改与删除冲突会让合并停在 `MERGE_HEAD` 和冲突索引上，之后每次运行都因为有未合并路径而拒绝执行，直到有人手动在 store 里跑 `git merge --abort`。中止本身失败时，记录为 `merge-abort-failed`。`memory-sync.sh` 后台启动的推送如果在 `disown` 之前就已结束，它不再以 1 退出（用立即返回的 stub 测试时 400 次里出现 9 次）。breaker 测试套件不再固定 sleep 0.3 s，而是等后台推送真正退出。
- `sync-link-projects.sh --dry-run` 现在能预报它自己的迁移和收编会引起的链接冲突（#273）。在 aries 上，#209 的 dry run 预计 15 个迁移、0 个冲突，真跑之后却报了 5 个链接冲突：dry run 什么都不创建，后面几轮只看磁盘。现在 dry run 把后面几轮要读的每一次跳过的写入都记下来，链接和清理两轮因此能看到计划中会建的条目（连同它的 origin、路径和 checkout），也能看到计划中要建或要删的链接，包括 profile 链接再指向另一个链接的情况。`--help` 和 `docs/configuration.md` 写明了它仍然模拟不到的部分。`tests/test-sync-link-projects-remote.sh` 新增 `dryrun` 一节，在同一个 fixture 上先 dry run 再真跑，要求两者的计划完全一致。在今天的 aries 上，main 和这个分支的 dry run 输出相同，都是 70 行、0 个冲突。
- 在 Kimi 下，`session-end-cleanup.sh` 会释放结束会话的 `--once-per-session` 标记目录（#274），即 `<runtime>/kimi-session-context/<session_id>.<hook>.once`。以前从没有东西删它们，作者的主机自上次重启以来已经积累了 12 个。清理只匹配原始 session id，只删空目录。用同一个 id 恢复的会话现在会再拿到一次上下文。
- CI 或 `docs/ci-gates.md` 清单点名的脚本、测试套件或 eval 不在仓库里时，`check-ci-checklist.py` 现在会报错（#276）。以前它只比较两边点了哪些名字，所以少了一个套件它照样通过，而 CI 里跑那个套件的步骤会失败。
- `ci-local.py` 给每个 job 一个独立的空 npm 全局前缀（#278）。以前 workflow 里的 `npm install -g` 会装进开发者自己的全局包：插件清单那个 job 安装 CLI 时改写了本机已装的 `claude`，两个 gate 同时跑还会在那个目录里互相踩（npm `ENOTEMPTY`，2026-11-17）。现在 `NPM_CONFIG_PREFIX` 指向 job 自己的前缀，它的 bin 排在 `PATH` 最前，npm 缓存仍然共用。workflow 自己指定的前缀、`sudo npm install -g` 和 `npm config set prefix` 仍会改到主机。nvm 拒绝这个变量，所以加载 nvm 的步骤不带它运行：步骤文本里看得出 nvm 时从一开始就不带，输出里出现 nvm 的拒绝时再不带它跑一次；输出会写明，JSON 里列在 `no_npm_prefix` 下。`docs/ci-gates.md` 写明了仍会出错的两种 nvm 写法。
- 会话开始时的 "Next TODO" 一行按 TODO.md 的渲染结果来读（#279）。代码块里的 `#` 不再结束 owner 小节，代码块里的 `- [ ]` 也不算条目。owner 字样折到条目后面几行时，这一条现在也会跳过，以前只读第一行。优先级标记和 owner 字样各只写一处。列表项和代码块按 CommonMark 的列规则判断，剩下的差异列在 PR 里。在本仓库的 TODO.md 上，选出的条目不变。
- `ci-local.py --clean-home --json` 的 stdout 现在只有记录本身（#280）。以前 `clean HOME: …` 这行提示打在 stdout 上、排在 JSON 前面，所以凡是读 clean-home 记录的（`land-pr.py --record`、`/green`）都解析失败。现在提示改走 stderr，文本摘要末尾仍有 `[clean HOME]`。
- 内置的 resolve-eval 用例从 worker 的启动器获取 pytest（#285）。三个 `synthetic-*` fixture 运行的是 `python -m pytest`，其 pytest 来自 `$HOME` 下的用户 site 目录。把 `HOME` 指向别处时，`test_resolve_eval.py` 的 15 个测试有 3 个失败，dry run 报告 `UNMEASURED: 3/3`。这些 fixture 现在带一个 `{pytest}` 占位符，只有内置用例会通过 `worker_utils._pytest_launcher` 展开它。用户提供的 `test_cmd` 原样运行：旧的 `resolve_interpreter` 会改写任何实例命令开头的 `python`，现已删除。
- 每个 Codex profile 都能拿到 Clade 的 hooks 和 agents（#287）。profile（`CODEX_HOME=~/.codex-profiles/<name>`）读取的是它自己的 `hooks.json` 和 `agents/`，但 `install.sh` 只写 `~/.codex`，所以拥有自己文件的 profile 一个 Clade hook 接线都不运行（作者日常使用的 profile 是 10 个里的 0 个）。`install.sh` 现在把 hooks 合并进每个 profile 自己的 `hooks.json`，把 agents 装进它自己的 `agents/`，规则与 `~/.codex` 相同：profile 自己拥有的条目，或者 Codex 曾当作 home 使用的目录里缺失的条目（此时会创建）。它从不通过链接写入，并且每个文件单独报告一行。
- 可选库 source 失败时，不再让 `set -e` 的同步脚本在 bash 3.2 下中止（#288）。在 `set -e` 下，即使 `source` 处在 `||` 或 `if` 测试里，bash 3.2.57 也会在它失败时退出；bash 5 不会。五个脚本里的六处（`memory-sync.sh`、`sync-health.sh`、两处 `sync-push.sh`、`sync-setup.sh`，以及 `fleet-install.sh --apply` 的远端步骤）依赖 bash 5 的行为，所以在 macOS 上缺一个库就会让一次推送、或之后所有健康检查停下。现在每处都在 source 前后关闭 errexit。远端步骤改为先检查文件，因为 POSIX `sh` 无论有没有 `set -e`，`.` 失败都会退出。`tests/lib/source-shape.sh` 固定了这种写法，因为 CI 上的 bash 5 看不出回退。
- 同步退避文件里的数字按十进制读取（#291）。前导零会被 bash 算术当作八进制。上一次计数为 `09` 时，`sync-push.sh` 的一次冲突标记运行因为算术错误丢掉了 `exit 1`，把冲突标记提交进 store、删除退避文件并以 0 退出；`memory-sync.sh` 遇到 `07000` 会过早打开窗口，遇到 `08000` 则跳过熔断检查。两个字段现在都在数字检查之后用 `10#` 读取。健康检查的测试不再用 hook 自己的公式计算期望时间，而是在固定的 POSIX 时区下比较字面字符串。
- `/loop` 清扫残余改动时不再提交 worker 日志、`node_modules` 或嵌套的 git 仓库（#292）。它会提交 `git status` 列出的每一个路径，只排除 loop 自己的记录文件，曾因此把一次运行的影子检查点仓库共 13,053 个文件扫进一个仓库的 main 分支并推送。现在它还会跳过 `logs/claude-tasks/`、任意深度的 `node_modules`，以及位于另一个 git 仓库内的任何路径（有 `.git` 条目或是裸 git 目录），并对每个嵌套仓库警告一次，附上跳过的路径数。
- `/loop` 的 supervisor 从 stdin 读取 prompt，loop context 里的 `git status` 也有了上限（#302）。prompt 包含整个 goal 文件和 `.claude/loop-context.md`，原本是 argv 里的单个参数，而 Linux 拒绝超过 128 KiB 的单个参数：工作树一脏（某次运行有 13,094 行 status），claude 还没启动就以 `Argument list too long`、exit 126 失败。prompt 现在通过 here-string 传入，context 里的 `git status -sb --untracked-files=normal` 在 200 行处截断并统计其余行数。
- `pre-tool-guardian` 失败即关闭：它以 `"onFailure": "block"` 接线，超时从 5 s 提高到 15 s（#289）。在 Claude Code 2.1.331 上，guardian 超时后命令仍会未经检查地运行：2026-11-26 有一次 Workflow 运行的 283 个 Bash 调用里有 7 个如此，这次运行自己的构建把它所在的 cgroup scope 饿死了。早于 2.1.295 的 CLI 会忽略这个键。`secret-scanner` 仍然失败即放行，因为它的约定是从不拦截。为 2.1.331 升级排队的其他检查都没有带来变化；`docs/research/2026-11-26-claude-code-2.1.331-rechecks.md` 给出了每一项的结论。
- Clade 为 Kimi Code 写入的每个 hook matcher 都加了锚点（#290）。Kimi 把 matcher 当作不带锚点的 JavaScript RegExp 使用（在 2.7.3 的 `matchHooks.ts` 中读到），所以 `Edit|Write` 也会选中 `mcp__notes__Write` 之类的 MCP 工具，`Bash` 会选中 `mcp__shell__Bash`。`install.sh` 现在把每个非空 matcher 写成 `^(…)$`，并就地改写旧的无锚点 Clade 条目，而不是再加一条。空 matcher 仍表示全部。
- 在 Kimi Code 下，模型能看到 `init-profile`（#301）。技能扫描器把它的 "the SessionStart hook will inject" 这类行当作 Claude 的 hook 生命周期，于是 Kimi 的技能视图把这个技能隐藏了。但 Kimi 会通过 `--once-per-session` 在第一个 prompt 时交付 `session-context.sh`，所以这个技能在那里能用。现在，如果一处 SessionStart 上下文注入点名的每个 hook 都以这种方式交付，就算作已适配。`iloop` 仍然只限 Claude。
- Codex 插件的技能描述不再出现 "Codex, Codex" 或字面反斜杠（#299）。`regen-codex-plugin.py` 在本来就提到 Codex 的文字里也把 "Claude Code" 换成 "Codex"，而且不解码带引号描述里的 YAML 转义，于是 `next` 以 `\"What should I work on next?\"` 的样子到达模型。带引号的标量现在像 YAML 加载器那样解码，运行时名称的改写会跳过已经提到 Codex 的段落、列表或表格。五个生成的技能有变化：`next`、`tasks`、`linear`、`web-search` 和 `verify`。
- `pre-tool-guardian.sh` 对超过 128 KiB 的 Bash 命令和其他命令一样拒绝或改写，不再放它未经检查地运行（#295）。每条拒绝理由都把整条命令放进一个 `jq --arg`，而 Linux 拒绝超过 131,072 字节的单个参数，于是 jq 根本启动不了，hook 不作任何决定就以 0 退出，`onFailure: "block"` 也拦不住。现在各个值通过 stdin 交给 jq，理由只引用前 2,000 个字符并附截断标记，拒绝失败时打印一份固定的拒绝，改写失败时拒绝这次调用。pkill 规则在长命令上不再耗费平方级时间（286 KB 时为 40 s）。作者 30 天的 transcript 里没有一个 Bash 调用超过这个上限（约 432,000 个中 0 个），所以这个问题是潜伏的。
- worker 检查点保存的内容与在 worker 的工作树里执行 `git add -A` 会暂存的完全一致（#297）。影子仓库是新建的，它自己的 `info/exclude` 为空，所以只被工作树 `.git/info/exclude` 忽略的文件会进入快照；实际上这些是 Claude Code 的运行时文件。hook 现在复制工作树的 `info/exclude`（链接工作树则从公共 git 目录读取），传入它的 `core.excludesFile`，从影子索引中删去规则现在匹配到的未跟踪路径，并记录被规则匹配到的已跟踪文件。它仍然失败即放行，并能在 bash 3.2 下运行。
- `ci-local.py` 在三种情形下改为按 GitHub runner 的方式运行。这三种情形是 2026-11-21 两个仓库把 CI 迁到自有机器时暴露的。(1) runner 标签不区分大小写比较，与 GitHub 一致：`runs-on: [self-hosted, macOS, macserver-public]` 在 Linux 上是平台跳过，而不是在 Linux 上执行它的 macOS 步骤；`X64`/`ARM64`/`ARM` 标签或托管的 `-arm` 镜像按架构跳过；裸 `runs-on:` 下方的标签（`- label` 列表、`group:`/`labels:` 映射）会被读取，注释不算标签。(2) push 触发只按 `tags:` 过滤、且没有其他会被分支推送或 PR 触发的事件的工作流，是标签层：在不带标签的 head 上跳过并给出原因（与 schedule 层相同），在带标签的 head 上、用 `--all`（会列出它）或 `--job` 时运行。tag 与版本号一致性检查在每个分支 head 上都失败的 `release.yml` 不再让整次运行变红。(3) 每个 job 有空的 `$RUNNER_TEMP`、`$GITHUB_WORKSPACE`，每个步骤有新的 `$GITHUB_ENV`、`$GITHUB_PATH`、`$GITHUB_OUTPUT`、`$GITHUB_STEP_SUMMARY` 和 `$GITHUB_STATE` 文件。写入 `$GITHUB_ENV` 的值对该 job 之后的步骤生效，优先于 job 的 `env:`、低于步骤自身的 env；`$GITHUB_PATH` 条目排在之后步骤 `PATH` 的最前；runner 无法读取的文件会让写它的步骤失败。此前 `echo dir >> "$GITHUB_PATH"` 会失败，而在托管 job 内运行时步骤会写入外层 job 的文件。输出只写不读：`${{ steps.<id>.outputs.* }}` 仍为未证明，表达式形式的 `runs-on:` 也仍为未证明。新代码在 `configs/scripts/ci_local_runner.py`，由已到 1,500 行上限的 `ci-local.py` 导入；`install.sh` 把它复制到脚本旁边，Codex 的 `green` skill 也打包它。`tests/lib/ci-local-runner.sh` 新增用例和 22 个变异，每个在去掉对应修复后都会变红。
- 每周的 Dependency Audit 任务恢复为绿。`orchestrator/web` 中的 `npm audit --audit-level=high` 对 lockfile 报出两个高危公告：vite 6.4.3（`GHSA-9jrq-w75r-8gcw`、`GHSA-rq7h-c2jc-7f22`，以及它内置的 `launch-editor`：`GHSA-698v-4r3x-3vcv`、`GHSA-r825-w8mm-5pxw`、`GHSA-587h-7wmj-h5pm`）和 source-map-js 1.2.1（`GHSA-68fv-2mgg-jv7q`）。2026-10-12 至 2026-11-16 的六次定时 CI 运行全部在这一步失败。用 `npm audit fix`（不是 `--force`）把 vite 升到 6.4.6、source-map-js 升到 1.2.4，都是现有版本范围内的补丁升级；`package.json`、`--audit-level` 和该任务本身都未改动。按 CI 的方式验证：`npm ci`、审计（0 个漏洞）、构建，以及在 vite 开发服务器上跑的 11 个 Playwright 测试。

- `kimi-usage` 在服务器 30 秒启动窗口内未应答时，不再留下仍在运行的 `kimi web`。`SpawnedServer.__enter__` 在启动循环中抛错，而 `__enter__` 抛错会跳过 `__exit__`，于是启动的服务器继续挂在用户的 Kimi 登录上、在调用方放弃后仍刷新其令牌。现在它会先停止服务器再重新抛出。`test_a_server_that_never_boots_is_stopped` 启动一个从不应答的 `kimi`，在旧代码上失败。

- dotfiles 同步仓库不再把 Claude Code auto-dream 的锁文件（`.consolidate-lock`）和会话日志（`projects-memory/*/logs/`）纳入 git；`sync-health.sh` 改为在原生 MEMORY.md 上限 25,000 字符的 80% 时提醒，而不是 25,600 字节。Claude Code 2.1.283 自带后台记忆整理（auto-dream），作者账号上被服务端开关关闭，在作者主机上从未触发过（任何 Claude 配置目录和同步仓库里都没有 `.consolidate-lock`，仓库历史中也没有）。一旦开关打开，`sync-push.sh` 会提交这个锁——它记录本机 PID，mtime 就是 dream 的时钟，另一台机器 pull 后时钟会被重置——还会把原始会话日志推到 GitHub。上限值读自二进制（`Z3=25000`，与去掉首尾空白后的 index 字符串长度比较）；按字节计数在非 ASCII 的 index 上只会提早、不会推迟提醒。已有的同步仓库在下一次 push 时补上这两条规则。

- `/loop` 文档里的两种 goal 写法现在都能收敛。loop skill 里的 goal 示例是普通列表，runner 读成 `Goal: 0 open / 0 total`，收敛无从判断；`configs/templates/loop-goal.md` 有 18 个复选框，其中 15 个是任何任务都勾不掉的 Verification Checklist 行（9 个 Auto-Verifiable、6 个 Human-Verifiable），照模板写的 goal 永远不会收敛。示例的需求改成 `- [ ]` 项，成功标准注明由 verify 命令或 `--holdout` 判定；模板的清单行改成普通列表，供 supervisor 阅读、loop 不计数，也不再声称由 worker 勾选或由 `.claude/blockers.md` 卡合并。`tests/test-loop.sh` 把两种写法喂给真实 runner（旧文件红、现在绿）。这是对照 Rieseberg 的 ambition 一文时发现的（[笔记](docs/research/2026-11-09-rieseberg-ambition.md)），但缺陷本身与该文无关。

- `/loop` 不再把"什么都没改"的 worker 所绑定的 goal item 勾掉。按 Tier-2 规则（"跳过、记录、继续"，每个 task brief 都有）放弃的 worker 会在没有任何改动的情况下以 0 退出；两个 worker runner 都把它算作成功，`node_verify` 对没有改动的迭代直接判通过，coordinator 随即把条目标为完成——一次运行可能什么都没做就报告 `CONVERGED`。两条路径都复现了（`--max-workers 1` → `run-tasks.sh`，`2` → `run-tasks-parallel.sh`）。现在两个 runner 都把每个 task 的结果（`changed` / `unchanged` / `failed`）写入 `CLADE_TASK_OUTCOMES`：工作树内容哈希通过 index 的副本计算，合并的 worktree 分支则看它相对 merge base 的 diff。`loop_goal.py` 通过必填的 `--outcomes` 读取该文件，只勾选 task 为 `changed` 的条目，其余记为 withheld，缺少文件时拒绝对账。`tests/test-loop-goal.sh` 新增 13 项检查，其中 8 项端到端检查有 7 项在旧代码上失败；三个变异（分类器恒为 `changed`、合并结果默认 `changed`、并行合并循环不记录）各自都会让测试变红。

- 项目 auto-memory 现在会进入 dotfiles 同步仓库，因此有了 git 历史。`sync-link-projects.sh`（由 `sync-pull.sh` 在会话开始时运行）原来有四个缺陷：用 `find -maxdepth 3 -name` 按目录名找项目，区分大小写、取第一个结果，所以 `projects-memory/clade` 找到的是某个仓库的 `.git/clade`，从来不是 `~/projects/Clade`；编码丢了开头的 `-`，它建的链接都落在 Claude Code 从不读取的目录里；`set -e` 下的 `((linked++))` 让它处理完第一项就退出；也没有任何东西把本地 memory 目录搬进仓库。作者的主机上因此有 24 个非空 memory 目录（共 29 个）不在任何仓库里，其中包括本仓库会话加载的那一个。现在它扫描 `~/.claude/projects`、`$CLAUDE_CONFIG_DIR/projects` 和每个 `~/.claude-profiles/*/projects`，分三步。*Adopt*：用一条 tar 管道把真实的 memory 目录复制到 `projects-memory/<key>/` 并写入 `.project-path`（它在 `$HOME` 下的路径），用 cksum 核对每个文件，换成符号链接，原目录保留为 `memory.pre-sync-<stamp>`。*Prune*：只删除能证明是错的链接，即指向 `.project-path` 属于别的项目的条目，或者所在的 slug 在本机没有任何 memory 根目录能产生。*Link*：在 Claude Code 读取的 slug 处补建缺失的链接（非字母数字字符换成 `-`，依据 2.1.283 二进制，它按 canonical git 根目录定位 memory），从不替换已有链接。私有项目（`private-projects` 或 `conversation-mode`）三步都跳过；它已有的指向仓库的链接会换成核对过的本地副本。是否提交由仓库自己的 `git status` 决定，所以因运行被杀或锁被占用而没提交的 adopt，下一次运行会补上提交。仓库里同一文件内容不同、或仓库名已被别的项目占用，算冲突：什么都不动，写进 `~/.claude/.sync-memory-conflicts`（`sync-health.sh` 在每次会话开始时打印它，直到解决），并每天一次写进 `~/.claude/.sync-conflicts.log`。这个 hook 30 秒超时，所以超过 `CLADE_SYNC_LINK_BUDGET` 秒（默认 10）后不再开始新的目录，下次会话继续。在该主机布局的副本上（32 核，负载 73-83），首次运行 15.0 秒、没有推迟任何目录，之后每次约 4 秒；预算设为 2 秒时，同样的积压分四次会话完成。`--dry-run` 列出将要做的改动。`tests/test-sync-link-projects.sh`（114 个用例）通过链接读取 memory，检查仓库的 git log 和 `sync-health.sh` 的输出；其中 64 个在旧脚本上失败，29 个在本改动的第一版上失败，39 个守卫各自被移除后都会让测试变红。未做：项目已从本机删除的 memory 目录仍留在本地（该主机上 6 个；slug 有损，也没有留下 transcript）；15 个按目录名命名的旧条目没有合并或改名；`memory-sync.sh` 仍只在 `~/.claude/projects` 下写入时立即提交，所以在 profile 里的修改要到下次会话开始才进入 git。

- 纠错检测不再把含糊的说法、问句或粘贴内容当成用户在纠正 Claude。在一台
  机器上，单独的“应该”（口语里多半是“大概”的意思）是 230 条纠错记录中 80 条
  的唯一触发词；“要不要”因为含有“不要”而触发；粘贴进来的网页自带
  “Go back”“actually”。每次误触发都会告诉模型“检测到纠正，去写一条规则”，
  一个项目就这样积累了一批根本没纠正什么的规则。现在匹配时跳过
  `<pasted_content>` 块和“要不要”，保留“你应该”“不应该”；提示里写明触发词，
  并要求模型先判断用户是否真的在否定它做过的事，再决定写不写规则。用全部
  230 条历史触发回放：原来触发 215 次，现在 134 次，没有新增误触发。

- 停止前的完成度检查不再在 Claude 等用户回复时把它打回去。Claude Code 把
  Stop 的提示词钩子当作一个“条件”交给评估模型判断（条件成立才返回
  ok:true），而原提示词开头写的是“用户的任务都完成了”，于是一轮以向用户
  提问结尾、用户的大目标还没完成时，就被判为不成立。结果 Claude 被打回去
  补一句“我在等你”、把裸的 `{"ok":true}` 打印进对话，或者替用户做决定：
  一台机器上抽样到的 15 次拦截全是这种情况，其中三次让它替用户选了手机
  颜色、表的材质和表带。现在提示词改为判断“现在可以停下”这个条件：在等
  用户、在等后台任务（`background_tasks`）、已经被打回过一次
  （`stop_hook_active`）都算成立；原提示词没有 `$ARGUMENTS`，评估模型根本
  看不到这两个字段。用默认评估模型 Haiku 4.5 实测：在那 15 次真实停顿上，
  已部署的提示词 45 次判断里打回 7 次，main 上的 3 次，新版 90 次里 0 次；
  在合成用例上，main 的提示词对“第二次拦截”3 次全拦，并把 18 次没做完的
  停顿里的 2 次当成“后台任务”放行，新版都是 0。
  `tests/evals/stop_completeness_eval.py` 可重跑合成用例；它会调用真实模型，
  所以需手动运行，不在 CI 里。

- 从未被调用过的技能无法被自动选中。Claude Code 把技能清单塞进一个字符预算
  （上下文窗口 × 每 token 字节数 × `skillListingBudgetFraction`，默认 1%——
  200k 模型上是 8,000 字符）；超预算时按每个技能的使用得分保留描述，其余只列名
  字；从未用过的技能得分为 0。2026-09-20 用 Claude Code 2.1.258 实测：清单
  66,408 字符、166 个技能，Clade 的 144 个技能里 103 个从未用过，默认设置下
  200k 模型会丢掉全部 142 个 Clade 描述，1M 模型丢掉 95 个。现在
  `configs/settings-skill-overrides.json`（由 `regen-skill-overrides.py` 生成、
  有漂移门禁）把所有 blog/seo/ads 子技能列为 `name-only`——仍由其 hub 通过
  Skill 工具分发——并把预算分数设为 0.06；`install.sh` 把它合并进
  `~/.claude/settings.json`，用户自己的条目优先。`check-skill-listing.py`
  复算预算，把"全新安装的 200k 模型能放下整份面向模型的清单"作为门禁，并能
  展示本机历史会保留什么（`--usage ~/.claude.json`）或默认情况
  （`--no-overrides`）。改动后，200k 的 Haiku 会话对七条针对最新技能的请求
  全部选中了预期技能。
- fast-run 改用 REST 接口（`gh api --method PATCH repos/{owner}/{repo}/pulls/N -F body=@file`）更新已打开的 pull request 的描述，不再用 `gh pr edit`。gh 2.45（Ubuntu 软件包仍在发的版本）每次 `pr edit` 都会向 GraphQL 查询 pull request 的 `projectCards`；GitHub 停用 Projects (classic) 后拒绝这个字段，所以编辑总是失败。调度器每 30 秒重试一次 pull request 这一步，且从不把任务标为阻塞，于是 pull request 打开后描述还要再改的任务（门禁结果、新的一次尝试）会一直等下去，没有任何提示。2026-12-01 在一个私有仓库里，这样一个任务在这一步等了 12 分钟：从推送（03:17:38Z）到换上 REST 包装脚本作为 gh 并重启守护进程（03:29:28Z）；不处理的话会一直等下去。自测里的假 gh 现在对 `pr edit` 返回 gh 2.45 的报错，因此改回 `gh pr edit` 会让 `attempts_run_out` 变红；这个变异登记在 `orchestrator/tests/can_fire/fast_run.py`。已经启动的 run 仍用它加载时的代码：给它的 `settings.commands.gh` 指向一个包装脚本，或在重新安装后重启它的守护进程。
- `revert-detector.sh` 不再因为同名文件报告从未发生的重复回退。在带有链接 worktree 的主检出里，编辑了 `sub/a.txt` 之后执行 `git restore a.txt`，`reverted_files` 会列出 `sub/a.txt`，这本来就是宽松的旁证；但下一次回退拿这个列表作比较，于是 `sub/a.txt` 的第一次恢复就成了 `repeat: true`。现在记录里多了 `repeat_files`，即本次 `repeat` 所依据的文件，之后的回退只与它比较。在链接 worktree 里、以及没有任何链接 worktree 的仓库里，宽松匹配仍和以前一样决定 `repeat`。此前写下的记录仍按 `reverted_files` 计算。

### 新增

- `mainline-ci.py tick --github-status CONTEXT` 把每个测过的 main 提交的结果，以该 context 作为 GitHub commit status 贴到提交上。红色的 main 因此显示在 forge 上、就在那个提交旁边，而不只记在 runner 自己的记录里。一次 tick 在门禁开始时贴 `pending`，绿贴 `success`，红或 flaky 贴 `failure`。二分结束后再贴一次 `failure`，写明肇事的合并，或说明这棵树为什么没有二分。git 中途失败时，`pending` 改为 `error`。树已经测过的 head 什么都不贴：状态在测这棵树时的那个提交上。状态通过 `gh api` 发到 tick 所 fetch 的那个远端的 URL 所指的仓库，而不是 `gh` 自己会挑的那个（它先找 `upstream` 远端）；发帖失败只打印，不改变 tick 的退出码。不加这个选项时从不调用 `gh`。此前红色的 main 只写进 `red/<sha8>.json`，加 `--blockers` 时再写进 runner 所在主机上一个文件的一行，而合并 PR 的人不会去看那里。
- `configs/scripts/fast-run.py`（快跑）把一张任务图一直跑到 PR 合入，全程无人值守。计划就是一份 `/tasks` 计划，每个任务另外写一个 `verify` 命令；`start` 导入后立即返回，剩下的由 `systemd --user` 下的守护进程完成。每个就绪任务有自己的 worktree 和一个无界面 worker（`claude -p`、`codex exec` 或 `kimi -p`）。worker 退出后，由调度器自己检查：有没有提交、工作区是否干净、是否只改了任务拥有的文件；然后跑 `verify`、每个 head 只跑一次的仓库门禁（`ci-local.py --json`）和 `land-pr.py`，任何失败都写进下一次尝试的任务说明。并行宽度 = 就绪任务数，再受每个运行时的槽位和内存准入限制；effort 按任务类型查表，从不为了快而降低。卡住的 worker 会被停掉；被限流的运行时进入冷却，不消耗尝试次数；worker 报 `BLOCKED:` 只停下这个任务和依赖它的任务；守护进程重启后会接管仍在运行的 worker。`--self-test` 离线跑 40 个场景和 6 组单元检查，`orchestrator/tests/can_fire/fast_run.py` 里的 122 个变异每一个都必须让它变红；在 macOS 上它也能通过，那里守护进程以分离进程运行。2026-11-28 的一次实跑中，真实的 claude、codex、kimi CLI 和真实的 `ci-local.py` 各完成并合入了一个任务（gh 和 land-pr 用的是替身）。参考：`docs/reference/fast-run.md`；调研：`docs/research/2026-11-28-fast-run-dispatcher.md`。
- fast-run 遇到平台拒绝合并时会重新合并，而不是立刻阻塞。`land-pr.py` 以 18 退出（平台拒绝合并：必需的检查还在跑、评审还没给、分支规则只在特定时段放行合并）时，任务留在 `landing`，等 `backoff_seconds`（每次翻倍，最多 `backoff_cap_seconds`）后用同一份门禁记录再合一次；不会重新起 worker、跑 verify 或门禁。只有平台持续拒绝超过 `land_refused_minutes`（新设置，默认 60；设为 0 则和以前一样，第一次拒绝就阻塞）才阻塞，原因里写明拒绝了几次、持续多久，并引用平台最后的回复。每次拒绝都记为一条 `land-refused` 事件，带上决定它的数字（已过时间、延迟、窗口、是否重试）。`unblock` 会重新开始计时；被拒绝的合并也不再占用 git 或 gh 失败时的三次重试。2026-11-30 有一次运行里的四个任务在等发布时段时都因退出码 18 被阻塞。两个自测场景和六个变异固定了这一行为。
- `fast-run.py unblock --own PATH` 让一个被阻塞或失败的任务在本次运行剩下的时间里可以改动 `owns` 之外的文件。以前没有任何办法：调度器的范围检查看的是整条分支，负责人替任务提交的文件会被当成越界退回；skill 建议的后续运行也会被拒绝，因为这个未完成的任务仍然占着它的其他文件。2026-12-01，一个往 `configs/scripts/` 加了两个模块的 fast-run 任务就卡在这里：文档检查会数这个目录里的脚本，而写着这个数的 `docs/facts.json`、`docs/how-it-works.md` 和 `mcp-package/README.md` 都不归这个任务。`--own` 只接受字面的相对路径。只要有可能同时运行、尚未完成的任务占着这个路径，它就会被拒绝：可以是同一次运行里、和本任务之间没有依赖先后的任务，也可以是另一次运行里的任务。从 unblock 排进队列的那一刻起，运行就占着新加的路径；任务的 PR 正文会写明负责人加了哪些路径。skill 的建议和它的规划指南已同步改写；计划里绝对路径、用 `..` 跳出仓库或带通配符的 `owns` 条目，现在在 `tasks.py` 之前就会被拒绝。一个自测场景和 10 个变异固定了这一行为。
- fast-run 在门禁失败时会去检查基线，只因基线本身就失败的任务会被挂起。在负责人 2026-11-30 的运行里，一个在基线上本来就失败的 UI 测试让两个任务的门禁变红（分别跑了 14 分 40 秒和 18 分 29 秒）；在另一个仓库里，四个 worker 各花掉一次尝试去发现同一个红色基线，并各自报告了一遍：门禁变红后什么都不提交的 worker 会带着报告阻塞，但每个任务仍要花掉一次尝试，负责人也仍会收到每个任务一份报告。现在在新设置 `check_base`（默认 true）下，门禁在具名步骤上失败时（`<workflow> › <job> › <step>`；配置了门禁命令时为 "the gate command"），调度器会用同一个门禁去跑分支所基于的提交 `merge-base(head, <remote>/<base>)`：每个基线提交每次运行只跑一次，在一个分离的 worktree 里，占一个门禁槽位，记录写在 `gates/base-<sha12>.json`，任务则在新阶段 `base_wait` 里等待。若基线在完全相同的步骤上也红，任务会被挂起：阻塞而不是打回，下一份任务说明会要求合并基线。每个红色基线只报告一次，无论它挂起多少任务：一条 `red-base` 事件、仓库 `.claude/blockers.md` 里的一条记录，以及运行的 `blockers.md` 里的一组，列出它挂起的任务和各自的 `unblock` 命令。基线通过，或者基线没法跑出结果（超时、环境引导失败、记录无法读取），任务照旧打回，并说明原因；基线在别的步骤上失败，任务也打回，并指出它的哪些步骤在基线上同样失败。运行中的一次合并会把新的基线末端跑一次门禁，并放行所有在那里步骤通过的被挂起任务；如果判定所依据的末端在此期间又被另一次合并越过，任务会在最新的末端上再查一次。`unblock` 立刻放行一个任务，正在等这次复查的任务也一样，`check_base: false` 保持旧行为。新的 `fast_run_selftest_base.py` 里的 12 个自测场景和 28 个变异固定了这一行为。
- `/fast-run`（快跑）从对话里启动调度器：目标已经在对话里时说一句 快跑 即可，也可以写 `/fast-run <目标>`（Codex 里是 `$clade:fast-run`，Kimi Code 里是 `/skill:fast-run`）。会话先确认 `fast-run.py`、`gh` 和 `origin` 远端都在，读仓库的门禁（`ci-local.py --list`）和 `Env bootstrap:` 行，再把目标拆成任务：每个任务拥有自己的文件，并写一个 `verify` 命令（`references/planning.md`：一个任务就是一个 PR，并行宽度来自互不重叠的文件集合，共享文件放进最后一个任务）。它校验计划、启动运行，并在对话还在时清掉它能处理的阻塞项。会话自己从不启动其他 agent CLI，所有 worker 都由调度器启动。Codex 插件把调度器、它的模块、`ci-local.py` 和 `land-pr.py` 打包在 skill 旁边，有一个测试在空 HOME 下用打包的 `validate` 校验 skill 里的示例计划。`configs/CLAUDE.md`、`CODEX_AGENTS.md`、`KIMI_AGENTS.md` 里的委派规则现在把并行写入交给 fast-run，并写明说 快跑 就是明确要求启用每个已安装运行时的 worker。
- `branch-sweep.py` 按类别列出一个仓库的全部远端分支；加 `--apply` 时，只删除分支顶端正好是某个已合并超过一天的 PR 的 head 的那些。删掉它们不丢任何东西：提交还在 PR 里，PR 页面能一键恢复分支。下列分支一律保留：开着的 PR、开着的 PR 的 base、受保护的分支、`archive/` 和 `backup/` 下的分支、PR 合并后又有新提交的分支、已关闭未合并的分支、从没有 PR 的分支；最后两类会列出来交给人决定。合并不到 `--min-age-hours`（24 小时）的 PR 先不删，因为合并它的会话可能还在用这个分支。`--apply` 先写日志（每个分支的名字、sha、PR 和恢复命令），在别的仓库的 checkout 里运行会拒绝，删除时带着读取时那个 sha 的 lease，所以中途有人推送过的分支会被拒绝删除（退出码 3），不会丢。`--enable-auto-delete` 打开 `delete_branch_on_merge`；`--apply` 从不改这个设置。2026-11-27 本仓库有 19 个分支，每个都正好是已合并 PR 的 head；它们已删除，`delete_branch_on_merge` 已打开。`/merge-pr` 遇到之前会话留下的分支时，会指向这个脚本。
- `doc-align.py apply` 和 `sync` 会点名每一个被改写且带日期的行（#294）。sync 可能改写带日期的验证行里的计数，却对日期只字不提：2026-10-23 它把一个 hook 计数改成 35，日期却仍是 2026-07-13，而那天第 33 个 hook 还不存在。现在写完修复后，它会在 "re-verify, then update its date" 标题下列出每一个这样的行（显示修复后的内容）。它只报告：修复保留，日期从不自动改，退出码不变。新的 `--self-test` 在 fixture 仓库上驱动 CLI。
- `configs/CLAUDE.md` 有了只降不升的大小上限（#296）。`install.sh` 把这个模板安装为全局 CLAUDE.md，Claude Code 会把它载入每个会话，超过 40,000 字符时发出警告。以前没有门禁度量它，它从 20,322 字符（2026-10-17）涨到了 32,376（2026-11-26）。`test_conventions.py` 现在在模板超过 32,555 字节（它在 2026-11-26 的大小）时失败，在低于这个上限 1,000 字节以上时也失败，因此一次删减会在同一个 diff 里降低上限。没有删减任何指引。
- `uninstall.sh` 会把 Clade 的 Codex 和 Kimi hook 接线再拿掉，而且只拿掉这些（#298）。先 `install.sh` 再 `uninstall.sh` 之后，`~/.codex/hooks.json` 里仍有全部 10 个 Clade handler，`~/.kimi-code/config.toml` 里仍有全部 12 个 Clade `[[hooks]]` 条目，每一个包装的都是这次卸载刚删掉的 hook。`codex-hooks-merge.py --remove` 会在 `~/.codex/hooks.json` 和每个 profile 自己的副本里，拿掉命令以 Clade 适配器开头的每个 handler，以及因此变空的分组。用户自己的 handler 保留；如果某个 handler 按位置计算的信任键发生了移动，会被点名，以便在 `/hooks` 里重新审查。没有任何 `hooks.json` 再引用适配器时，才删除适配器目录。Clade 的 Kimi `[[hooks]]` 表会被删除；有 `tomllib` 时，结果必须解析为原文件恰好减去这些条目。`config.toml` 和 Codex 的信任状态从不改动。
- `/linear ABC-123` 把一个 Linear issue 当作一次 delivery 做完，Claude Code、Codex 和 Kimi Code 都能用。它通过 Linear 的 MCP server 读取 issue（`https://mcp.linear.app/mcp`，skill 里写了每个运行时的一行配置）；issue 已关闭、属于别人或已有打开的 PR 时就停下，否则用 `--issue` 在 `abc-123-<slug>` 分支上开一次 delivery，本地跑完检查，再开一个以 `Fixes ABC-123` 开头的 PR，由 Linear 的 GitHub 集成去改 issue 状态。它会起草一条先说结论的 issue 评论，主人说 yes 才发；它不会自己改 Linear 里的任何东西。背后的调研见 `docs/research/2026-11-26-linear-integration.md`。
- delivery 可以记下它在做的 tracker issue。`delivery start --issue ABC-123`（Linear 或 Jira 的 key，或 GitHub 的 `#123`）把 key 转成大写存下，像分支一样在恢复时保持不变，并在 `show` 和 `evidence` 里显示；格式不对的 key 在写任何状态之前就被拒绝。随后 `/create-pr` 在 PR 正文第一行写 `Fixes ABC-123`，如果是几个 PR 中的一个则写 `Part of ABC-123`，Linear 和 GitHub 正是靠这些词关联和关闭 issue。
- **先合并，后测试：不排队，不重跑门禁** —— `configs/CLAUDE.md` 新增一条全局规则，并配两个脚本。PR 只在自己的 head 上跑一次门禁；只要该记录对这个 head 是绿的，且 head 能干净地合进当前默认分支，就合并；之后 main 前进，绝不是重跑门禁的理由。`land-pr.py <pr> --record gate.json` 检查 PR 处于打开、非草稿、以默认分支为 base，记录指向它的 head 且为绿（极简格式 `{head, exit, summary, ended}`，或 `ci-local.py --json` 的输出，后者现在带 `head`、`dirty`、`exit`、`ended`），并对刚 fetch 的默认分支做 `git merge-tree --write-tree` 确认无冲突；随后执行 `gh pr merge --match-head-commit <head>` 并等到 `mergedAt`，退出码 10-21 分别对应每种拒绝。`mainline-ci.py tick` 是合并后测试的一次 tick：持锁（被占时退出 75），在专用 worktree 里对每个新的默认分支 tree 只测一次，红了重跑一次以判定 flaky，再在 `--max-probes` 之内二分上次绿记录之后的 first-parent 合并，写 `history.jsonl`、原子替换的 `latest.json`，以及指名罪魁或说明为何未能二分的 `red/<sha8>.json`；`mainline-ci.py status` 在绿记录比 `--fresh-hours`（36）新时退出 0，最新一条为红时回退到历史里最近的绿。systemd 示例：`configs/templates/mainline-ci.{service,timer}.example`。版本号在发布切版时从待发布说明生成（`/ship` 现在优先用 changesets、towncrier、scriv 或 release-please）。`/merge-pr`、`/create-pr`、`delivery` 和新项目模板都写明了合并条件；`delivery` 不再要求 base 前进时同步。证据来自一个私有仓库 2026-11-10 的测量：每个 PR 约跑三次 17 分钟的完整测试（head 一次，加上 main 前进后的重跑），逐 PR 改版本号一天造成 28 个改号提交，基于覆盖率的选择在 37 个 PR 上仍选中 91% 的测试秒数。19 个共享用例（`merge_then_test_cases.py`）既是两个脚本的 `--self-test`，也是 `test_land_pr.py`/`test_mainline_ci.py`；`can_fire/merge_then_test.py` 中的 29 个变异各自让 self-test 变红。Codex 插件的 merge-pr 技能随附 `land-pr.py`，并刷新了缓存戳。
- `/loop` 会记住失败的尝试。过去 supervisor 每轮只看到 commit 数，失败或什么都没改的 task 不留下任何它能读到的痕迹，下一轮会用同样的方式再规划一次；一个永远无法完成的 goal item 会每轮都被尝试，直到 `--max-iter`（在旧代码上实测：4 轮尝试 4 次）。现在 `loop_attempts.py` 在各道关卡之后把每个 task 记入 `<state>-attempts.jsonl`：是否落地，若没有则记录原因，包括从 worker 的 stream-json 日志中取出的它自己的最后一条消息。下一轮 supervisor prompt 会为每个仍未完成的条目附上 "Prior attempts that did not land"。同一条目 3 次未落地后（一次尝试加两轮改进，即 ScientistTwo 在剪枝一个 idea 之前给它的工程预算，arXiv:2609.19644 附录 A.2），该条目被记入 `.claude/skipped.md` 搁置，绑定到它的 task 会被丢弃，每次丢弃都写入日志。全新运行从空账本开始，`--resume` 保留账本。worker 结果行新增可选的第三列：worker 日志路径。`tests/test-loop-goal.sh` 在两个 runner 下新增 22 项检查，其中 18 项在旧脚本上失败；7 个变异各自都会让测试变红：去掉全新运行时的清空、绕过过滤、不注入上下文、不读取 worker 消息、每次未落地都写一条搁置记录、去掉"仅限未完成条目"的限定、丢掉串行日志路径。

- 同步仓库出口的隐私闸门。`sync-push.sh` 不再推送任何提到私人项目
  （`~/.claude/private-projects`）或私人关键词（`~/.claude/private-keywords`）的
  内容：命中的行从只追加的日志里删掉，其他命中的文件整个不提交，并记录在日志里。
  会话开始时会自动把对话模式项目登记进去；在 `~/.claude/private-sessions/` 里
  标记过的会话，不管从哪个目录启动，都使用对话模式的纠错提示。起因是一台机器的
  同步仓库已经把 87 条私人对话的预览推到了 GitHub。

- 对话模式项目。不是代码库、而是对话的仓库（人设、日记之类）可以用
  `.claude/conversation-mode` 声明。这类仓库里，纠错提醒要求在回复里一句话改正，
  而不是写规则，并指向项目自己存放教训的文件；会话开头保留 git 状态、交接文件、
  项目自己的规则和语言约定，去掉主机指纹、其他项目的规则、模型和验证指引、技能
  路由；项目规则也不再自动晋升进 CLAUDE.md。对话原文也不再写进
  `cross-project-rules.jsonl`——它会同步到 dotfiles 仓库的远端，一台机器上的这份
  文件里已经有 87 条来自这类仓库的原话预览。这是为一个人设仓库写的，它此前已有
  103 条规则（90,172 个字符）被晋升进每次对话都会加载的上下文。详见
  docs/configuration.md。

- `/reverse-engineer-anything`，通过 `/equip` 从 [morluto/rea](https://github.com/morluto/rea)
  （MIT，提交 `d28b41e`）吸收——本项目第一个 Layout F（`.agents/skills/`）上游。
  技能承载 REA 的调查工作流（目标路由、证据分页、分阶段调查）和六份分目标参考
  文档，与上游逐字节一致，使未来 `/equip sync rea` 保持干净的三方合并；REA 引擎
  本身仍是外部 `rea-agents` npm 包，由用户单独安装（`npx rea-agents setup`，审计
  中记为 DEP-01）。两个上游维护者内部技能经审查后跳过。为了让这类布局可被审计，
  `equip_common.py` 的 `detect_upstream_skills_dir()` 现在也会探测 `.agents/skills/`
  ——AGENTS.md 开放标准路径——在 `configs/skills/equip/references/project-layouts.md`
  中记为 Layout F，并由 `test_equip.py` 覆盖。Codex 处置：`specialized-opt-in-workflows`。

- `/frontend-design` 现在把"设计感"作为可检查的规则携带，而不是形容词。
  `references/design-rules.md` 写明 4px 间距网格、字体上限（最多 2 个字族、
  4–6 个字号、3–4 个字重）、动效时长表、状态清单、四个审查宽度和营销套话禁用
  表，每条都写成 lint、截图或 grep 能检查的形式；`references/design-review.md`
  是截图审查循环：P0–P3 严重度阶梯、二十条审查问题和逐页 Definition of Done。
  流水线新增 Style DNA 步骤、新产品先出三个明显不同的方向、业务页之前先建组件
  样板页、先打磨一个代表页再扩展。`design-lint source <dir>` 是这些规则里静态可
  见的那一半——间距网格、字体与几何尺度、动效表、token 纪律、文案——覆盖
  CSS/SCSS、HTML、JSX/TSX、Vue、Svelte、Astro 代码树，只在两条可访问性底线上
  FAIL，其余以带具体位置的 WARN 报告；顺手修掉的一个盲点是：移除 outline 的
  `:focus` 规则不再被当作"已恢复焦点样式"，`html` lane 同样受益。
  `configs/rules/frontend.md` 会在编辑 UI 文件的那一刻注入短版规则。
  `references/signature-motion.md` 覆盖动效表之外唯一允许越界的地方——主视觉
  intro 与滚动驱动的产品叙事：词汇（scrub、pin、scrollytelling、分镜编排）、
  两种原型及其预算（intro 1.8–2.6 秒分四拍、idle 每 8–12 秒至多一次细微动作、
  指针响应 4–12px / 2–5°、100vh 场景 pin 在 400–500vh 滚动距离上）、四种实现
  路线及各自适用场景（默认序列帧 + canvas + ScrollTrigger，只有用户需要操控
  产品时才用实时 3D）、"动效必须表达产品能力"的语义规则及一个检测类产品的
  完整示例，以及写代码之前必须先有的分镜表。`design-lint source` 会读
  `.js`/`.ts`，但只做三项运行时检查：滚动劫持（`wheel`/`touchmove` +
  `preventDefault`、整页吸附库）、未封顶的 `devicePixelRatio`、没有可见性门控
  的渲染循环。
- `/kimi-usage`：按 Clade 的 95% 目标节奏展示 Kimi Code 套餐额度（5 小时窗口、
  有则含周窗口、月窗口及其 kimi/code 拆分），并提供 `setup` / `style` / `theme`
  配置 Kimi footer。`install.sh` 在检测到 Kimi Code 且用户没有自定义状态栏命令时，
  会把 `~/.kimi-code/tui.toml` 的 `[status_line]` 接到 Clade 的指示器上——
  `Clade git:(main)  ● +3% (29d) · 5h 0% (5h)`（Kimi 自己的 `[status_line]
  items` 列表可把模式徽标或模型名加回来）
  ——即 Claude Code 状态栏与 `codex-usage setup` 在 Kimi 侧的对应物。数据来自
  Kimi 自己有文档的本地服务 API（`kimi web` 的 `GET /api/v1/oauth/usage`，
  loopback token），优先复用运行中的实例，否则为本次调用临时启动一个；从不读取
  OAuth 凭证文件。

## [0.3.1] — 2026-09-02

### 安全

- orchestrator 的控制面此前完全不需要认证。所有路由与两个 WebSocket 对任何能
  连上这个 socket 的人开放，而 `start.sh` 一旦检测到 Tailscale 就绑定
  `0.0.0.0` —— 这正是文档推荐的部署方式 —— 所以"它只在 loopback 上"从来
  不成立。任意一个写操作路由都能开出一个 session，其 worker 会以启动服务的
  账户身份、以绕过权限的方式运行；而 `GET /api/settings` 会原样返回
  `webhook_secret` 与 usage hub tokens。现在由 ASGI middleware 强制要求
  bearer token —— 与 `BaseHTTPMiddleware` 不同，它同样能看到 WebSocket scope。
  默认关闭，规则与本仓库对 `webhook_secret` 已有的约定一致：没有配置 token 即
  拒绝，除非显式打开 `api_allow_unauthenticated`。token 在首次启动时生成，写入
  保存逻辑已经 chmod 0600 的设置文件。三个豁免项都在
  `orchestrator/api_auth.py` 中逐条说明：SPA 外壳与版本探测、已签名的 GitHub
  webhook，以及 usage ingest —— 且仅在 `usage_ingest_token` 已设置时豁免，
  从而顺带关掉了该端点原先"为空即开放"的默认行为
- 设置中的 secrets 在返回时按 key 名后缀打码；若保存时回传的仍是掩码，则保留
  已存储的原值。设置面板会整体 round-trip 这个对象，没有这层保护的话，第一次
  保存就会把每个 secret 覆盖成它自己的掩码
- CORS 实际放行了所有来源。`allow_origins` 是精确匹配列表，因此
  `http://localhost:*` 这个默认值谁也匹配不到，而旁边的 regex 自己就把请求放
  行了。现在 regex 覆盖 `https`（TLS 前端不再被静默拦截），并收紧到 Tailscale
  真实使用的 CGNAT 段 `100.64.0.0/10` —— 此前它对整个 `100.0.0.0/8` 授予了
  CORS，而其中大部分是公网可路由地址。配置项在精确比较前会去除首尾空白，
  空格分隔值里的 ` http://b` 不再静默失配
- worktree 只隔离工作树，不隔离 `.git`。在 worker 的 worktree 内，
  `git rev-parse --git-common-dir` 解析到父仓库，因此 agent 可以写入
  `<main>/.git/hooks/pre-commit`，并在操作者下一次提交时执行。现在 worker
  在启动前对父仓库的 hooks 与 config 取快照，若发生变化则拒绝验证与提交
  （`worker_git_surface_guard`，默认开启）
- 这条逃逸现在不只是被检测，而是被阻止：可选的 Landlock ruleset 让共享的
  `.git/hooks` 与 `.git/config` 对 worker 进程本身不可写
  （`worker_sandbox`，默认关闭）
- `install.sh` 升级路径从不写入 deny 规则。`templates/settings.json` 带有
  `Read(~/.ssh/**)`、`Read(~/.aws/**)`、`Read(~/**/.env)`，但合并分支只写
  `.hooks` 与 `.statusLine`，因此所有在 deny 列表出现之前安装过的机器，
  `permissions` 一直是 null —— 而 worker 正是以绕过权限的方式启动的，deny
  规则是最后一道约束。合并只做 deny 的并集，绝不扩大用户自己的 allow 列表
- worktree 隔离失败时静默放行。所有失败路径都丢弃了 git 的 stderr 并让 worker
  留在共享检出上；现在会直接抛错，而不是让未隔离的 agent 在操作者本人的工作树
  里运行（`worker_require_worktree`）
- worker 的 secret denylist 发布时是空的，因此一次都没有生效，持久化的 worker
  输出中从未真正脱敏过任何内容
- 签名只能证明事件来自 GitHub，不能证明事件作者有权指挥一个绕过权限的 worker。
  由 webhook 触发的工作现在要通过 fail-closed 的 actor 校验，且该校验完全从
  payload 本身计算（`orchestrator/webhook_trust.py`）—— 路径上没有任何可能
  fail open 的 API 调用
- 会在 fork PR 上运行的那两个 workflow，恰好就是没有做 SHA pinning 的两个，
  而它们运行时带写权限。现在每个 `uses:` 都是 commit SHA，由
  `configs/scripts/check-action-pinning.py` 强制
- 危险命令 guardian 此前按子串而非命令位置匹配，并且从未真正拦住 `rm -rf ~`。
  现在它还会拦截会杀掉自己启动进程的 `pkill -f` 模式
- FastAPI 的 pin 把 orchestrator 锁死在 starlette 最后一个有漏洞的版本上。
  `fastapi==0.131.0` 要求 `starlette<1.0.0`，而 0.52.1 是 0.x 系列发布过的最后
  一个版本 —— 所以这不是版本滞后，而是一条 pin 之内无解的安全下限。当时它上面
  有两个 HIGH：`GHSA-wqp7-x3pw-xc5r`，通过 `StaticFiles` 的 UNC 路径实现 SSRF
  与 NTLM 凭据窃取，而 `server.py` 正是把 `StaticFiles` 挂在 `/web` 上；以及
  `GHSA-82w8-qh3p-5jfq`，`request.form()` 对
  `application/x-www-form-urlencoded` 静默忽略大小与数量上限。另有两个
  MODERATE。现在 `fastapi` 升到 0.141.1（只要求 `starlette>=0.46.0`），并在
  `orchestrator/requirements.txt` 里直接 pin `starlette==1.6.0`，每条 advisory
  都写在 pin 旁边 —— 安全下限落在本仓库自己的文件里，而不是藏在另一个包的
  metadata 中
- correction 流水线曾把用户的 prompt 原样写到三个地方：`history.jsonl`、一条
  谁都没注意到的 lib 缺失回退写入，以及 cross-project-rules 预览。`redact.py`
  一直存在，但这条路径上从未调用过它。现在会调用，且只调用一次 —— 在
  correction 判定之后，这样对不产生任何写入的 prompt 就不会启动 `python3`；
  又在裁剪 prompt 之前，因为先裁剪可能把一个 token 截到检测阈值以下，从而把
  半截凭据留在磁盘上。`python3` 不可用时，hook 用回退模式检测并整条扣留 prompt
  而不是做替换：实测那套 sed 回退会把一个 48 字符 key 留下 16 个字符。
  `redact.py` 另外补上了现有模式都够不到的下划线 key 形状，`checks.sh` 的内联
  回退也同步带上了它
- 结构化事件、SQLite 中的运行时文本、traces、sessions 与 provider 流在持久化前
  统一脱敏（`orchestrator/runtime_redaction.py`），worker 的 stdout 与 stderr
  也经过流式 redactor，因此原始凭据不会落到日志文件或数据库行里
- 七处 hook 与 script 调用点写在固定、可预测的 `/tmp` 路径上 —— edit shadows、
  skill-suggest 节流、radar 与 sync-push 锁、watchdog 的 pid 与日志。在共享主机
  上，第一个创建 `/tmp/claude-edit-shadows` 的账户就占有了它，其余账户的 hook
  全部 fail open：这台 40 个账户的机器上，除一个账户外所有人的 correction
  pairing 都被静默关掉了，且没有任何提示。现在七处全部改由
  `configs/hooks/lib/runtime-dir.sh` 派生，它在路径被抢占时 fail closed ——
  必须不是 symlink、属主为当前 euid、权限 0700。旧路径直接弃用而非迁移，清理
  也只会碰我们自己留下的陈旧文件
- prompt secret-scanner 一次都没有真正告警过。它唯一的输出是
  `hookSpecificOutput.additionalContext`，却被配成 `async: true` —— 异步 hook
  没有回到本轮对话的通道，所以每一条凭据告警都被直接丢弃。现在它与旁边的
  `correction-detector.sh` 一样同步执行
- 一次 MCP skill 调用会冻结排在它后面的所有并发请求。`mcp_server.py` 在
  `async def` 里调用了带 300 秒超时的 `subprocess.run`，一次运行就把 event loop
  堵死整个时长；而 `task_factory/ci_watcher.py` 在 status loop 调度的协程里调用
  `check_output` 且完全没有超时。两处现在都改用
  `asyncio.create_subprocess_exec` 加 `wait_for`；超时与取消路径都会 SIGKILL
  整个进程组并排空管道，因此一个自己又派生了工具的 agent 运行不会留下残留进程

### 新增

- worker 自报开销：spawn 带 `--output-format stream-json`，
  `orchestrator/agent_output.py` 读回 `total_cost_usd`、按模型的 `modelUsage`
  与真实 token 数，并把事件流投影回纯文本，因此所有既有日志消费方不受影响
- 按模型计价（`config.py:_MODEL_RATES`）取代此前对所有模型套用 Sonnet 单价的
  做法 —— 那让 Opus 低估 1.67 倍、Haiku 高估 3 倍，而 token 预算闸与路由
  break-even 分析都依赖这个数字
- 新增 `quota_exhausted` 错误类别。余额耗尽与用量窗口耗尽都返回 429，此前会以
  30 秒退避一直重试到耗光本次运行的预算；现在两者都直接中止
- 停止 worker 时，先把它写下的内容以 `wip:` 提交保存到它自己的分支，再强制移除
  worktree —— 包括循环检测与卡死超时这些无人值守的自动路径
- worker 从它唯一的验证提交到 worktree 被强制删除之间没有任何记录，因此
  "第 14 次调用还对、第 15 次就错了"根本无从观察。现在 `worker-checkpoint.sh`
  在 agent 每次写入后，把整个 worktree 提交到它之外的一个影子仓库；独立的
  `--git-dir` 意味着独立的 index，checkpoint 不会与 worker 自己的提交争用。
  最终 SHA 与次数会在清理删除该仓库前写进 evidence bundle
  （`worker_checkpoint_shadow`）
- attempt evidence 现在是不可变、带版本与摘要链的 `clade.evidence/v1` 记录，
  且增量写入。此前验证结果只在终态一次性写入，一旦崩溃就丢失了"在哪里出错"
- `configs/scripts/red-phase-audit.py` 会把一个 commit *新增* 的测试拿到它的
  父提交上跑：本来就能通过的测试并不需要这次改动。它是诊断而非门禁；它的触发率
  取决于传给它的采样量（实测 19-33%），不是固定属性，因此此处不给具体数字。`--self-test` 用一正一负两个对照问这把尺子还能不能
  变红 —— 一个无法触发的检测器报出的干净 0% 和真正干净的代码库一模一样，而本
  仓库确实发布过这种情况 —— CI 每次 push 都会跑这组对照
- reward hacking 的缺口现在是被测量而不是被声称的：test-integrity 检测器针对
  带标注的对抗语料（`evals/hack_cases/`）打分，召回率 60% → 100%、误报
  27% → 7%；各信号计数交给 oracle 判断而不是直接判失败；resolve eval 会重跑
  held-out 测试，因此只糊弄可见测试集的补丁会被报为 GAMED 而不是 RESOLVED
- output styles（`configs/output-styles/`）—— 唯一一个修改 *system* prompt 而
  非追加用户消息的原语，因此能触及 `CLAUDE.md` 到不了的轮次。全部带
  `keep-coding-instructions: true`，且 `install.sh` 不会激活其中任何一个，
  选择权仍在用户
- `/radar` —— 三条泳道的 unknown-unknowns 发现（领域、从业者、自身使用），
  外加用于无人值守周度扫描的 `radar-cron.sh`
- `/outbound` —— 在产出物离开之前先验证它
- `/loop` 现在同时受挂钟时间（`--max-runtime`，默认 8 小时）与花费
  （`--max-cost`）约束，二者都在迭代之间检查；并新增 crash-safe phase
  recovery：只有显式、身份匹配的 `--resume` 才会恢复，普通启动忽略旧
  checkpoint，`--help` 不产生副作用
- 以 MIT 协议吸收 Müller-Brockmann 栅格与 Vignelli canon 两个设计 skill，
  以及 `design-lint` —— 一个针对渲染结果的校验器，会先解析 CSS 自定义属性
  再做对比度检查，并能捕捉跨反色区块的继承色对比度问题
- `frontend-design` 升级为平台感知的界面流水线，覆盖 web、Apple、Android、
  Windows、跨平台与演示文稿等目标
- 一批"跑真东西再断言"的闸：`check-cc-plugin-components.sh` 真实加载插件并把
  解析结果与代码树比对；`check-ci-checklist.py` 把文档化的提交前清单与 CI 实际
  调用的闸比对，并拒绝无法执行的命令；`regen-settings-example.py` 从
  `_SETTINGS_DEFAULTS` 生成设置参考；`check-references.py` 解析每一个 markdown
  链接、锚点与路径；`check-arch-map.py` 在架构图缺少某个 orchestrator 模块时
  失败；`doc-align.py verify` 为文档中由代码树推导出的计数把关
- correction-pairing 流水线新增 arXiv:2605.29442 测量出的协作类根因 ——
  自我汇报不实与违反约束现在可被提升 —— 且提升进全局 `CLAUDE.md` 的门槛改为
  按根因严重度判断，而不是按规则存活了多久
- Windows Git Bash 全新安装现在会把所有 hooks 与 status-line commands
  包装为经 `bash.exe` 执行，与已有 settings 的迁移路径保持一致
- `delivery abandon` 新增放弃过渡：面向已被取代、尚未发布的工作，要求精确的
  HEAD lease 与非空理由；已发布的 GitHub PR 只有在实时检查证明其在该精确
  head 上已 closed 后才能放弃
- 原生 `$codex-usage` workflow，显示 Clade 的 95% 目标使用节奏；通过已认证的
  Codex app-server 安全读取 rate limits；幂等配置 Codex 原生 five-hour 与
  weekly status-line fields；以及极简、可选图标、详细三种 styles，十种
  themes 与 JSON 输出

### 变更

- `opus` 与 `sonnet` 别名解析到 Opus 5 与 Sonnet 5；被取代的旧 ID 继续被接受，
  以保证既有 task 行与 evidence bundle 仍可解析。`configs/models.env` 现在会被
  `loop-runner.sh` source，而不再被硬编码的 `claude-sonnet-4-6` 覆盖
- orchestrator 的 worktree 迁出 `.claude/worktrees/` —— Claude Code 把该目录
  声明为自己的托管池，并会随 session 一起删除
- `task_queue.py` 与 `worker.py` 都已顶到 1500 行上限。DDL 拆到
  `task_schema.py`，worker 调度拆到 `worker_pool.py`（`worker.py` 继承它以绑定
  自己的 `Worker`）。行为不变
- 自动提交使用操作者本人的身份，并关闭 Claude co-author 署名
- README 把参考性内容移入 `docs/`，重新回到自己定的 300 行以内
- 生成的 MCP skill catalogs 现在与 manifest 对齐；生成的 Codex plugin 内容
  变化时会同步刷新 plugin cache version
- 所有分发面统一到同一个版本号。Codex plugin manifest 是唯一权威，
  `.claude-plugin/plugin.json` 由它生成，`clade-mcp` 的 `pyproject.toml`、
  `server.json` 与 `__version__` 全部报告 0.3.1 —— 此前该 package 在两个
  plugin manifest 都写着 0.3.1 的情况下，被钉在 0.2.0 长达 241 个提交

### 修复

- Claude Code 插件宣称提供 37 个 agent 与 14 个 hook，实际一个都没加载：
  `agents` 写成文件路径数组虽然符合 schema，却解析不出任何东西，而
  `plugin validate --strict` 对此照样返回 0
- 内存 watchdog 匹配不到 orchestrator 实际构建的任何命令 —— 它的模式要求
  `claude` 与 `-p` 之间还有一个 token —— 因此在内存压力下从未释放任何内存。
  它还会向 `sh -c` 外壳而非 agent 发信号，并且按 pid 而非存活时长排序
- worker 活跃度启发式读取的是 Claude Code 从未写过的记录路径，而它的测试
  自己构造了同样错误的布局，因此在永远返回 "unknown" 的情况下始终是绿的
- GitHub issue 创建超时会把一个任务分叉成不断增长的重复对；`task_id` 被写入
  每个 issue body，却从未被读回
- `/brief` 探测 `localhost:4000`，而 orchestrator 绑定的是 8765
- 两个消费方把 `.claude/loop-state` 当 KEY=VALUE 解析，而 `loop-runner.sh`
  写的是 `.claude/loop-state.json`，因此 session 启动时的 loop 横幅一直是空的。
  `converged` 现在会被持久化，而不再只是一个 shell 局部变量
- 每次 session 启动都会注入指向已被取代的模型代次的指引
- 重装现在会精确镜像每个 repo-managed skill 子树，清除陈旧或意外嵌套的
  内容，同时保留无关的用户自有 skill 目录
- Loop 完成对账现在由 coordinator 独占并 fail-closed：只有 worker、syntax、
  test 与最终 verify 全部通过后，才按精确 task-to-goal 证据勾选；即使
  leftover sweep 为空也会计入 worker 自建 commits，串行/并行 worker 失败
  均会传播非零退出码
- Loop supervisor CLI 失败现在会保留 provider 原始响应，并以独立、可恢复的
  `supervisor_failed` 结果立即停止，不再把失败当成空计划反复执行并误报为
  `max_iterations`；该结果及其他终止性执行失败都会返回非零进程退出码
- Loop planning 现在会保留原始 supervisor 输出、安全提取嵌套 JSON、限制
  planner tools、在 checkpoint 前初始化自定义 log 目录、只验证当前 iteration
  的变更、共享一个 task JSON parser，并以 worker 格式分发恢复任务
- 已经放弃的 `/loop` 运行此前被报成成功。现在会先判断是否收敛再判断上限，
  且目标项仍有剩余时 runner 以 2 退出
- Routing settings 会拒绝 `NaN` 与无限阈值，避免持久化无法通过 JSON
  round-trip 的数值
- `delivery abandon` 现在按分支发现 PR，而不是信任可能过期的 `published`
  标记——未记录的 open PR 会阻止放弃，在记录 head 上已 merged 的 PR 会被
  reconcile 而不是被误标为 abandoned
- Task 更新会在写入前，针对生效的 runtime 重新校验生效的已持久化 connection，
  而不是等到执行时才失败
- correction-history 的追加写不是原子的：并发写入者会把彼此的记录交错拼接，
  并让所有读取方读到被截断的内容
- PreCompact 的 prompt hook 因为缺少 `statusMessage`，把整个 prompt 打进了
  UI；auto-audit 则会把原始 prompt 片段提升进全局 `CLAUDE.md`
- 三条验证路径在非 Linux 上静默地什么都没测；PID 复用的保护在 macOS 上则
  从来就不存在
- pytest 输出现在只经由一份不受颜色影响的契约读取
  （`orchestrator/pytest_report.py`）；此前 resolve eval 与回归检测器在结构上
  都对带颜色的输出视而不见
- 设置参考文件声称覆盖所有 key，实际只有 75 个中的 33 个，其中一个还已经不是
  设置项
- CI 清单闸放过了一条会以 126 退出的文档化命令；另一个 syntax-check 闸在不安装
  依赖的 job 里 import 了 `aiosqlite`
- flow-skill 吸收留下的 135 条失效交叉引用、18 条指向同步从未拉取的上游文件的
  链接，以及吸收时被 1024 字符上限截断的 skill descriptions
- oracle 曾被交给一条对 86% 测试流量根本不适用的评审规则
- 文档曾要求用户运行一个从来不存在的 flow-skill 同步脚本

### 兼容性

- 从本版本起，控制面默认关闭。此前依赖免认证 socket 的部署，要么发送首次启动时
  写入 `~/.claude/orchestrator-settings.json` 的 bearer token，要么显式设置
  `api_allow_unauthenticated`
- `usage_ingest_token` 为空不再等于开放。向 hub 上报用量的节点需要在两端都配置
  该 token
- 被取代的模型 ID 仍被接受，既有 task 行与 evidence bundle 继续可解析
- `worker_sandbox`（Landlock）与 `worker_checkpoint_shadow` 默认关闭；
  `worker_git_surface_guard` 与 `worker_require_worktree` 默认开启
- `/web` 在 UI 构建之前返回 503。`web/dist` 是唯一可服务的根目录，而它被
  gitignore，所以全新检出没有 UI：`orchestrator/start.sh` 会在首次运行时构建，
  也可以手动执行 `cd orchestrator/web && npm ci && npm run build`。此前的回退是
  挂载 Vite 的 *源码* 树，其 `index.html` 加载 `/src/main.tsx` —— 没有任何浏览器
  能执行这个页面
- 删除 `reaction_configs` 与 `patrol_auto_ideas` 两个设置项。它们都被发布在设置
  参考里却无人读取；而把 `reaction_configs` 按发布的样子接上去比删掉更糟：
  `config.py` 里的那份副本只包含 `reactions.DEFAULT_CONFIGS` 五条规则中的三条，
  且 `ReactionExecutor` 是整体替换而非合并，任何照抄生成的参考文件的人都会
  静默丢掉两条 reaction 规则。`reactions_enabled` 与 `min_workers` 现在是真的
  生效了
- FastAPI multi-worker orchestrator 仍为 Claude-specific

### 升级

```bash
pip install --upgrade clade-mcp
./install.sh          # 同步 skills、hooks、scripts —— 以及 deny 规则
```

Codex 原生安装：

```bash
codex plugin marketplace add shenxingy/Clade
codex plugin add clade@clade
```

## [0.2.0] — 2026-07-13

### 新增

- 带 20 个生成式核心 workflows 的 Codex 原生 plugin
- Codex `SessionStart` context hook 与危险命令 `PreToolUse` guardian
- 通过 `CLADE_RUNTIME=claude|codex|auto` 选择的 provider-neutral MCP runtime
- 可配置 Codex sandbox，以及必须显式开启的 permission bypass
- 确定性的 Codex skill generator 与 CI drift gate
- Codex 和 `clade-mcp` 0.2.0 的完整中英文文档

### 变更

- `clade-mcp` 内置 workflows 从 0.1.0 的 29 个增加到 32 个
- MCP server、Python package 与 registry metadata 统一为 0.2.0
- `clade_list_skills` 会显示当前 execution runtime
- Root README 明确区分 Claude Code、Codex plugin 和 MCP 三种使用入口

### 兼容性

- 已有 MCP 配置仍默认使用 Claude runtime
- Codex 用户应安装原生 plugin，不应在 Codex 内部重复挂载 `clade-mcp`
- FastAPI multi-worker orchestrator 在此版本中仍为 Claude-specific

### 升级

```bash
pip install --upgrade clade-mcp
```

Codex 原生安装：

```bash
codex plugin marketplace add shenxingy/Clade
codex plugin add clade@clade
```

## [0.1.0] — 2026-04-02

### 新增

- Clade 首个公开 release
- 初版 `clade-mcp`，包含 29 个 coding workflows，通过 Claude 执行
- Claude Code skills、hooks、agents、scripts 与 FastAPI orchestrator

<!-- 0.3.1 发布时没有打 tag：release commit 里写明打 tag 与发布仍由操作者决定，
     因此这里的 compare 链接指向该 commit，而不是并不存在的 v0.3.1 tag。 -->
[0.3.1]: https://github.com/shenxingy/Clade/compare/v0.2.0...32961e4
[0.2.0]: https://github.com/shenxingy/Clade/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/shenxingy/Clade/releases/tag/v0.1.0
