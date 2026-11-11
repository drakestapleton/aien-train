# btwave: 平衡三进制谐波波导与先予后取互惠算力引擎 (Bilingual Summary / 双语概述)

[English Specification (CONTRACT.md)](CONTRACT.md) | **简体中文 / Bilingual Summary**

## 简体中文概述 (Simplified Chinese Summary)

`native/btwave/` 是完全基于纯自举 OM-2 (`om2`) 编写并由三阶段定点编译器 `omc`（源自 `seed0.hex`
`baaf081fe6055a768485c5d25d7435681ce00b04cfa80b26c48169f78944e14d`，编译器二进制 SHA-256
`f4fa7951816bbd09c5eaaae6692852a70c3c305164b365027c5b683dec7d63e9`）直接编译为静态 Linux
AArch64 原生机器码的非二进制算力与验证引擎。仓库内不包含任何 C、C++、Rust、Python 或 Shell 实现与门禁脚本。

### 核心架构与非二进制设计

1. **32 路平衡三进制 SWAR 代数 (`native/btwave/trit.om`)**:
   - 采用单个 64 位无符号字打包 `32` 个平衡三进制位 `{-1, 0, +1}`（高 32 位为正载波掩码 `pos32`，低
     32 位为负载波掩码 `neg32`，编码密度 `2.0 bits/trit` [`MODELED`]）。
   - 通过 OM-2 `abstract Trit32 ulong ops rotr rotl` 与构造函数后置契约强制执行正负位平面互斥不变量
     `((pos32 & neg32) == 0)`；任何非法重叠状态在运行时立即触发契约陷阱 `10`（退出码 `110` [`MEASURED`]）。
   - 单指令 `ROR #32` 完成全部 32 路并行取反（`1 op` [`MODELED`]），零硬件乘法完成 32 路三进制波乘积，
     无分支 SWAR 位计数差值计算 `[-32, +32]` 精确内积，并在 ARM64 恒定时间模式 `dit 1` 与寄存器擦除
     `scrub 64` 保护下执行。
   - **多尺度平衡三进制环面编解码 (`M = 6`) 与暗共识零态 (`Dark Consensus`)**: 在对称整数格
     `[-364, +364]` 上实现 `3^6 = 729` 个状态的双射编解码（`729/729` [`MODELED` & `MEASURED`]）；零值
     精确映射为全零静默载波 `bt6enc(0) = 0`（激活载波数为 `0` [`MODELED` & `MEASURED`]），消除二进制阈值漂移。
   - **三维三进制通道重构超立方体全部 `16/16` 顶点 (`M = 3`)**: 利用 `3^3 = 27 > 16` 个三进制状态精确恢复
     四维布尔超立方体的全部 `16/16` 个顶点（[`MODELED` & `MEASURED`]），突破了 `R^3` 中任意
     `4` 个中心二进制超平面最多只能切分 `14 < 16` 个严格符号象限的几何障碍（已在 Lean 4 与 Wolfram 中独立证明）。
   - **Sylvester Walsh-Hadamard `H16` 正交扩频波码**: 最小汉明距离 `d_H = 8`（[`MODELED` & `MEASURED`]），
     无误差纠正全部 `0, 1, 2, 3` 载波翻转或擦除故障，并对 `>= 4` 载波中点平局执行故障闭合拒绝（返回 `-1`）。

2. **跨核双工波导与先予后取互惠算力账本 (`native/btwave/ledger.om`, `wave_ipc.om`)**:
   - 利用 OM-2 `abstract CreditJ` 与 `abstract GrantJ` 在编译期隔离贡献积分与授权提取额度；任何类型混用均被
     `omc` 以编译错误码 `7` 拒绝（`4/4` 类型交换变异体被拒绝 [`MEASURED`]）。
   - 使用链式 256 位 FIPS 180-4 SHA-256 工作量收据更新 `Lchain` 摘要（IPC 主节点通过 `host_give_round`
     先校验子节点返回的作业波形等于所发符号的 `job_wave(sym)`，不一致时返回 `-46`；再经 `rx_rcpt_ok` 调用
     `rcpt_eq` 对接收帧与重算收据执行 32 字节恒定时间比对，不匹配时返回 `-44` 而非 `-7`；
     `ldg_give` 内通过 `mode == 3` 翻转副本单字节触发 `-7`，`host_take_round` 在帧链前 8 字节与 `ldg_chid`
     不一致时通过 `mode == 5` 触发 `-11`），
     严格维护归纳安全不变量 `extracted <= contributed`：零贡献寄生提取（`-9`）与透支提取（`-10`）均被无泄漏拦截；
     所有拒绝路径保持 `epoch`、`contributed`、`extracted` 与 `Lchain` 完全不变，同时 `ldg_step` 在入口处将
     `Lresp` 清零（Lean 4 定理在 `(epoch, contributed, extracted)` 数值与准入位模型上证明该不变量，不包含 `Lresp`）。
   - 通过原生 `.om` `fork`、`pipefds`（定长 `80 B` 无头原始帧，零 JSON/Protobuf 开销）及 `cpuset`/`cpunow`
     将父节点绑定至 NVIDIA GB10 的 Arm Cortex-X925 核心 `16`、子节点绑定至核心 `17`（严格避开核心 `3, 7, 15`），
     实测完成 `8` 轮跨核双工交互与收据结算耗时 `168,610 ns`（[`MEASURED`]，每次运行不同，`evidence/BTWAVE-P0/ipc.stdout`）；
     主节点任一拒绝路径均在 `waitpid` 之前关闭管道端，子节点读到文件结束后退出，`btwave ipc` 以 `65`/`66`/`67` 退出而不会阻塞。

3. **纯 OM-2 门禁与变异测试套件 (`native/btwave/gate.om`) 及三重形式化证据 (`evidence/BTWAVE-P0/`)**:
   - `gate.om` 纯原生调用 `fork`/`dupfd`/`execprog`/`waitpid` 验证编译器固定哈希、3 次确定性二进制构建哈希、
     与 Wolfram `WolframLanguageEvaluator` 完全一致的确定性轨迹 SHA-256
     (`b0c6399a7ae894148e8e1678a272add68385bdf67d6221044ded82216fb73575`)、`23/23` 运行时/契约/溢出/IPC 变异体击杀
     及 `4/4` 编译期类型交换拒绝，生成确定性证据表 `evidence/BTWAVE-P0/receipt.tsv`（`66` 行）。
   - `evidence/BTWAVE-P0/lean/BtWaveProofs.lean` 在 Lean 4 (`v4.35.0` / Mathlib `v4.35.0`) 下完成全部核心定理与
     负向对照的形式化机器证明（零 `sorryAx`、零 `native_decide`、零自定义公理）。

---

## English Summary

`native/btwave/` implements a 100% pure seeded OM-2 (`om2`) balanced-ternary harmonic waveguide,
Give-Before-Take reciprocal compute ledger, and mutation-tested verification gate compiled directly
by the 3-stage seeded `omc` compiler (`f4fa7951816bbd09c5eaaae6692852a70c3c305164b365027c5b683dec7d63e9`,
bootstrapped from `seed0.hex` `baaf081fe6055a768485c5d25d7435681ce00b04cfa80b26c48169f78944e14d`)
on Arm Cortex-X925 silicon (NVIDIA GB10 SoC).

- **Algebra and Wave Codec (`native/btwave/trit.om`)**: 32-trit packed SWAR `Trit32` (`2.0 bits/trit`
  `MODELED`) with disjoint bitplane contract `(pos32 & neg32) == 0` (trap `10`, exit `110`
  `MEASURED`), 1-op `ROR #32` negation, zero-multiply wave product, `M = 6` (`729`-state) Dark
  Consensus codec (`bt6enc(0) = 0`), constructive `M = 3` `16/16` hypercube corner codec overcoming
  the `<= 14/16` binary central-hyperplane bound in `R^3`, and `H16` distance-`8` orthogonal wave
  spreading.
- **Reciprocal Ledger and Cross-Core IPC (`native/btwave/ledger.om`, `wave_ipc.om`)**: compile-time
  `CreditJ` vs `GrantJ` capability separation (`omc` error `7`), chained pure-OM-2 SHA-256 receipts,
  inductive `extracted <= contributed` enforcement, and headerless `80-byte` duplex `pipefds`
  frames pinned across Cortex-X925 cores `16` and `17` (`168,610 ns` `MEASURED` across `8` rounds,
  varies per run); the host checks each returned job wave against `job_wave(sym)` (`-46`) before
  crediting it and closes host pipe ends before `waitpid` on any refusal.
- **Contract and Evidence**: full specification in `docs/btwave/CONTRACT.md`; Wolfram oracle,
  Lean 4 proofs, and deterministic `66-line` mutant receipt (`23/23` mutants + `4/4` type swaps) in
  `evidence/BTWAVE-P0/`.
- **Not Run or Not Claimed**: GB10 GPU kernels, multi-host sockets/RDMA, LLM weight training, and
  production AEGIS authority remain `NOT_RUN`.
