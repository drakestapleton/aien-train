# aien-train

<!-- languages -->
[English](README.md) · **简体中文**
<!-- /languages -->

Pre-alpha 阶段。用 AIEN 自己的引擎（Omega，不用 CUDA，也不用第三方训练框架）训练我自己的语言模型，起步是一台 DGX Spark（GB10）。

待检验的论点：大型实验室之所以走到今天，是靠把海量数据和海量算力灌进一套边做边搭起来的技术栈。他们踩过的坑如今已经为人所知。如果我先把这段历史梳理一遍、把教训写下来，再围绕芯片的物理特性来设计训练（让计算留在数学核心上，不再每一步都把权重从慢速内存里流式读入），那么一台小机器也能第一次就用正确的方式训练出一个真正的模型。

`docs/` 中的每一项主张都链接到一个来源，或链接到 `evidence/` 中的一份凭证。每个数字都注明了测量它所用的芯片。

## 工作原理

**问题。** 在不用 CUDA、也不用第三方训练框架的前提下训练一个语言模型。每一次前向传播、梯度计算、优化器步骤、分词器和检查点，都是第一方的 Omega（`.om`）源码，由 [omega-mv](https://github.com/aien-dev/omega-mv) 中种子自举的 Omega 编译器 `omc` 编译。

**机制。** [Omega LLM](docs/omegallm/README.md) 是 [`native/omegallm/`](native/omegallm/) 中的一个仅解码器 Transformer。

- **构建。** [`tests/omegallm/build.sh`](tests/omegallm/build.sh) 把 `math.om data.om`、一个池单元、`model.om adam.om ckpt.om bpe.om cli.om` 和一个平台单元拼接成一个程序 `ollm`。
- **训练。** `ollm train` 读取 u16 词元，依次执行前向传播、交叉熵损失、反向传播和 Adam 更新步，并且每 `EVERY` 步写一次检查点。
- **评估。** `ollm eval` 报告留出集上每个词元的 nats。
- **在 GB10 上。** `gtrainf` 和 `gtrainb` 把权重和 Adam 状态一直保留在芯片上（[第 4 级起](docs/omegallm/README.md#gb10-gpu-training-rung-4)）。
- **规格。** [CONTRACT.md](docs/omegallm/CONTRACT.md)、[V1](docs/omegallm/CONTRACT-V1.md)、[V2](docs/omegallm/CONTRACT-V2.md)、[V3](docs/omegallm/CONTRACT-V3.md)、[BF16](docs/omegallm/CONTRACT-BF16.md)。

更早的 [NL1 实验](native/neuralese/README.md) 是在两个小型网络之间学习出的一条数值通道，它使用同一套工具链，只是规模小得多。

**设计选择及其理由。**

- **数学由外部裁判把关。** 内置的 `gcheck` 和 `adamck` 只是二进制程序自己对照自己的冒烟检查。梯度和 Adam 更新步的门禁是一个独立的、只用 Python 标准库写成的裁判程序：[`tests/omegallm/ORACLE.md`](tests/omegallm/ORACLE.md) 和 [`evidence/OMEGALLM/oracle/`](evidence/OMEGALLM/oracle/)。故意改坏的构建（变异体）必须通不过它。
- **精确且拒绝损坏的检查点。** 一次运行跑完第 0→40 步，与分两次运行跑完 0→20→40 步，得到的检查点逐字节相同。被截断、有位翻转或超长的文件不会被加载，而是以 10 至 15 的退出码退出（[状态表](docs/omegallm/README.md#status)）。
- **芯片结果与 CPU 对照检查。** 在第 10 级中，f64 的 CPU `eval` 输出的行与 GB10 的那一行 `E 60000 2243 1204466 449322` 完全一致（[`evidence/OMEGALLM/gpu-r10/README.md`](evidence/OMEGALLM/gpu-r10/README.md)）。
- **BF16 训练，f32 评估。** 这是 Drake 的决定，记录在 [CONTRACT-BF16 §7](docs/omegallm/CONTRACT-BF16.md) 中。

**预算演算。** 所有算术都用 WolframLanguageEvaluator 完成，每个数字都对照文件核对过。检查点保存参数以及 Adam 的两个矩，全部为 f64，所以每个参数占 3 × 8 = 24 字节，另加一个文件头：

- **v0，119,104 个参数，MEASURED。** `112+24*119104 -> 2858608` B。这正是 `ollm init` 写出的文件大小（下文可复现）。
- **v2，15,833,472 个参数，MEASURED。** `120+24*15833472 -> 380003448` B，约 362.4 MiB。`evidence/OMEGALLM/gpu-r7/cpu/ock-boundary.txt` 加载的正是这个文件。
- **训练时间，GB10 上的第 10 级，MEASURED。** 从第 250 步到第 60000 步，`gtrainb` 的墙钟时间合计 11,478.56 s。每步 `11478.56/(60000-250) -> 0.19211` s，总计约 3.19 h。
- **未计入：** 激活值、临时缓冲区以及 CPU 端。
- **芯片自身存储能放下多大的模型，MODELED。** GB10 物理笔记估计，完全放在芯片上的模型约有 100 万至 400 万个参数。这份笔记位于未合并的分支 [`physics/gb10` @ 001ec9a](https://github.com/aien-dev/aien-train/blob/001ec9a944023a4280791c1be6e7f6f3727afb01/docs/physics/gb10-training.md) 上，不在 main 上。

**局限与失败的尝试。**

- **NL1 没有达到主要目标。** 对每个种子，学习出的通道都只重建出 16 个输入中的 14 个，而不是 16 个中的 16 个。README 把这一结果记为在冻结的日程下目标 FAIL；没有靠调参把它调掉。
- **有一项梯度检查不得不被替换。** 在第 5 级，芯片上的梯度检查 `gcmp` 因 ReLU 分支翻转而失败（`evidence/OMEGALLM/gpu-max/gc-max.txt`，rc 45），随后被 `gcmp2` 取代。
- **模型很小。** 最好的模型是 v2 结构：15,833,472 个参数，在 TinyStories 上训练，留出集损失为每个词元 1.204466 nats。它不是聊天模型。
- **历史和经验教训笔记不在 main 上。** 它们位于未合并的 `study/*` 和 `docs/lessons` 分支上；见 [PLAN.md](docs/PLAN.md)。

### 在 CPU 上复现（离线，无需下载模型，无需 GPU）

环境要求：AArch64 Linux、POSIX `sh`、`git`、`sha256sum` 和 `cmp`。编译器直接由 omega-mv 的种子生成，不需要任何 C 工具链。

```sh
git clone https://github.com/aien-dev/omega-mv && cd omega-mv
git checkout 1fe5976d398646b17acabbf6d9dfae96b017e439
sh seed/omega-from-seed.sh            # ends RC=0
sha256sum seed/out/omc                # d6290c7663c2b4bafb59eb3fdf812476e977f4c144def71095c6248ef9b96b84
OMC=$PWD/seed/out/omc; cd ..
git clone https://github.com/aien-dev/aien-train && cd aien-train/native/neuralese
cat hadamard.om io.om check.om > /tmp/nl1-fixed.om && "$OMC" < /tmp/nl1-fixed.om > /tmp/nl1-fixed && chmod +x /tmp/nl1-fixed
/tmp/nl1-fixed > /tmp/nl1-fixed.out; echo rc=$?                 # rc=0, last line NL1FIX PASS
cmp /tmp/nl1-fixed.out evidence/fixed.stdout && echo SAME      # SAME
cat hadamard.om io.om affine.om learn.om > /tmp/nl1-learn.om && "$OMC" < /tmp/nl1-learn.om > /tmp/nl1-learn && chmod +x /tmp/nl1-learn
sha256sum /tmp/nl1-learn             # ea8aeebe161bd3319a319de2d7cb836c3014a5d1ae887348ee3e5db768ef50bd
/tmp/nl1-learn > /tmp/nl1-learn.out; tail -1 /tmp/nl1-learn.out   # NL1LEARN END, 15175 lines
```

- **正向用例。**
  - 固定通道检查逐字节复现 `evidence/fixed.stdout`。
  - 学习程序的二进制具有记录在案的 sha256。
  - 它的输出流与 `evidence/learned-final.stdout` 的每个字段都一致，只有实测的主机计时除外：`T` 行，以及 `R` 行中的 `encoder_ns`/`decoder_ns` 列（`experiment.json` 中的 `result_schema`）。
- **拒绝用例。** 把 `affine.om` 换成 [`mutants/`](native/neuralese/mutants/) 中的一个变异体，并与 `gradientcheck.om` 一起构建（`cat hadamard.om io.om mutants/gradient-sign.om gradientcheck.om`）。它能通过编译，随后以 61 退出；`update-sign.om` 则以 63 退出。记录在案的退出码见 `evidence/mutants.json`。

同样的纯 CPU 流程也适用于 Omega LLM 本身，只需使用 omega-mv `e5b32567` 的 omc（sha256 `2c824805…`；见[构建](docs/omegallm/README.md#build)）：

- 先运行 `sh tests/omegallm/build.sh`，然后 `ollm adamck` 输出 `A 5 3cd046ce38e38e38 0`。
- 变异体构建 `--mutant c` 以 41 退出。
- `ollm init v0.ck 256 64 64 4 256 2 16 52 20000 3000` 输出 `I 119104`，并写出 2,858,608 字节。
- 把这个文件截断到 100,000 字节后，`ollm eval` 以 10 退出。

大规模训练和芯片命令需要 TinyStories 数据以及经过授权的 GB10 时间窗口。它们不在本流程范围之内。

目录结构：
- `native/`：每个实验的第一方 `.om` 源码（`omegallm`、`neuralese`、`si19`、`omegese45`、…）
- `tests/`：这些实验的构建和检查脚本
- `docs/`：契约与报告（`docs/omegallm/`、`docs/si19/`、…）；`docs/PLAN.md` 记录工作流、目录和分支
- `evidence/`：每一次测量的凭证
- `docs/history/`、`docs/LESSONS.md` 和 `docs/physics/` 已在 PLAN.md 中规划，目前只存在于各自未合并的分支上

## 人类主导的智能体工程

开发遵循人类主导的智能体工程（HDAE）：由人类确定目标、架构、约束、验收标准和停止点；智能体在这些边界之内实现、执行检查、诊断故障并进行修改。对主张、验收和发布决定的责任仍由人工评审承担。

关于这一方法的文档说明以及一个系统软件案例研究，见 Gregory M. Kurtzer，[*Ginux: Building an Independent Kernel That Runs Linux Userspace through Human-Directed Agentic Engineering*（2026）](https://doi.org/10.5281/zenodo.23682548)。这里引用的是开发方法，并不能作为任何训练运行或早期实验已经通过的证据。
