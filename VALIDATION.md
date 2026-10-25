# IES B2C 0.1.0 验证记录

验证日期：2026-10-24。范围：LM-63-2002、Type B、TILT=NONE 的固定方向、下半球转换。示例均为原创数学数据，不是实测报告。

## 环境与命令

- Linux x86_64；CPython 3.12.14 和 CPython 3.13.5。
- 运行和测试均仅用 Python 标准库，无安装步骤、无联网运行。
- 语法目标为 Python 3.11+；未实际验证 Python 3.11、Windows 或 macOS。
- 两个版本均运行 python -m unittest discover -s tests -v 与 python -m compileall -q ies_b2c tests tools。

## 全套测试与审查结论

修复后的源码快照：5d0d7d2。两套运行时各通过 58 个测试；Python 3.12 用时 5.430 s，Python 3.13 用时 5.027 s。两个版本的 compileall 均成功，git diff --check 无问题。离线包的独立解压验收结果记录在下文。

独立审查发现 4 项需要修复的问题，无 Critical 级问题。每项均先写能复现失败的回归测试，再修复并重跑全套：

1. 极小非零光强在插值或积分中变成零。改用保常量的稳定凸插值，并拒绝会丢失正贡献的加权乘法；不伪造零流明。
2. 成功发布 JSON 后立即发生可捕获中断，可能留下孤立完成记录。现在发布前记录意图及文件身份，失败时按身份清理，不删除冲突外来文件。
3. 手工构造模型的可变列表/数组会在转换后改变元数据或源数据。现在只接受不可变元组和 bytes 承载的只读 double 向量。
4. 手工模型的描述区可插入 TILT 分隔符。现在在库边界拒绝该分隔符，避免生成损坏的 IES。

另保留两项非阻断已知问题：
- 错误类型的手工 scalar/angle 字段仍可能抛出 Python TypeError 或 OverflowError，而不统一为 PhotometricError。正常文件解析路径不受影响；建议通过 parse_type_b 获取模型。
- Python 3.13 开启警告时会出现 re.split 的位置参数弃用提示，不影响当前测试和执行。未宣称没有警告。

## 独立物理验收

解析夹具和 Type C 回读器不导入生产算法；另用独立的离轴字面量检查方向与非对称强度，不以往返一致或总流明代替方向核对。数据在实际序列化、回读后验证。

对间距 h（弧度）的线性插值，二阶导数上界 M 给出 Mh²/8 的误差界；双线性及 B→C 两阶段分别求和。Lambertian 的合计系数为 3；非对称 F=1+0.2x+0.3y+0.4z 的合计系数为 2√0.29+√0.20+√0.13。积分误差再乘下半球立体角 2π。断言另留点值 5e-12、积分 1e-10×max(1,精确流明) 的数值余量。这个界限只适用于这些光滑解析夹具，不扩展到任意输入或窄波束。

理论流明：常量 I=1 为 2π；Lambertian I=z 为 π；非对称 F 为 2.4π。

| 夹具 | 同时细化 B/C 的步长° | 最大观测点值误差 cd | 派生点值上界 cd | 输出流明绝对误差 lm |
|---|---:|---:|---:|---:|
| constant | 10 | 0 | 0 | 8.881784197e-16 |
| constant | 5 | 0 | 0 | 0 |
| constant | 2.5 | 0 | 0 | 8.881784197e-16 |
| constant | 1.25 | 0 | 0 | 0 |
| lambertian | 10 | 0.009978955045 | 0.01142315324 | 0.021359883 |
| lambertian | 5 | 0.002606276838 | 0.002855788311 | 0.005582283391 |
| lambertian | 2.5 | 0.0006623622818 | 0.0007139470776 | 0.001431491515 |
| lambertian | 1.25 | 0.0001663678435 | 0.0001784867694 | 0.0003621838103 |
| asymmetric | 10 | 0.005606084398 | 0.007176792824 | 0.008543953199 |
| asymmetric | 5 | 0.001428432514 | 0.001794198206 | 0.002232913357 |
| asymmetric | 2.5 | 0.0003566137409 | 0.0004485495515 | 0.0005725966061 |
| asymmetric | 1.25 | 9.034475687e-05 | 0.0001121373879 | 0.0001448735241 |

非恒定场的观测误差随细化下降；未要求每次恰好缩小四倍。窄波束仅用于显示非零方向峰值和有限网格误差，不套用上述界限。

## 资源实测

以下为独立 Python 3.12.14 进程，常量数据、完整 H、从解析开始到 IES 字节序列化结束的单次实测。峰值 RSS 包含夹具生成和运行时；不是跨机器性能承诺。

| 输入 H×V | 输出步长° | 输入点数 | 输出点数 | 探针数 | 秒 | 峰值 RSS KiB |
|---|---:|---:|---:|---:|---:|---:|
| 73×73 | 2.5 | 5329 | 5365 | 31249 | 0.165 | 11648 |
| 392×1000 | 0.1875 | 392000 | 924001 | 5000000 | 27.81 | 48112 |
| 1000×1000 | 90 | 1000000 | 10 | 1000020 | 7.567 | 75900 |

硬上限拒绝边界另有自动测试，包括输入字节、描述字节/行、数值 token、角轴、输入/输出点数和探针预算。上述最大预算运行不是无限规模或拒绝服务防护认证。

## 说明书命令核验

在干净临时副本执行 README 的四个示例命令：check、默认转换、1.25° 非对称转换、显式 point 几何近似。均返回 0；每个转换目录恰有两个产物，输出哈希与 JSON 一致，原始样例文件哈希不变。

## 已知限制

- 没有 Enscape、LuxCore 或其他渲染器实际导入/方向验收，不宣称兼容认证。
- 不宣称完整 LM-63 合规认证、测量准确度、近场模型或上半球数据。
- max-sampled-error 是采样点上的网格误差，不是全局界限。
- 输出文件系统必须支持硬链接；不支持时拒绝，不退化为覆盖写入。
- 可处理标准范围内的非均匀网格；不猜测 V=0..90、裁切数据、Type A、TILT 或反向转换。
- ies-b2c 是描述性项目名；仓库名称可用性检查不是商标或名称权利审查。

## 实现取舍与边界

- 采用 atan2/hypot 的等价球面计算式以保留极点附近的微小偏移；不改变固定方向约定。
- 输入端点必须精确匹配支持范围。测试对经过球面往返的方向采用 1e-10° 容差，不能拿该容差扩大输入范围。
- 极值范围若导致正贡献在中间运算中下溢，则明确拒绝；没有额外的高精度或缩放计算后端。
- 2026-10-24 的初次交付仅为离线包；后续 GitHub 发布验证单独记录，不用本地测试代替远端 CI。
- 源哈希用于追溯输入，不是对调用者自造模型的真实性认证。刻意绕过冻结对象或伪造哈希不在防护保证内。
- 文件身份清理覆盖普通可捕获中断；SIGKILL、断电和敌对并发目录替换不作保证。异常结束后应核对两份产物与哈希，不能只看 JSON 文件名。

## 完整测试输出（Python 3.12，修复后）

```text
test_check_and_convert (test_cli.CLITests.test_check_and_convert) ... ok
test_deterministic_across_input_names_and_output_directories (test_cli.CLITests.test_deterministic_across_input_names_and_output_directories) ... ok
test_does_not_delete_unknown_files (test_cli.CLITests.test_does_not_delete_unknown_files) ... ok
test_exit_codes (test_cli.CLITests.test_exit_codes) ... ok
test_geometry_cli_requires_opt_in (test_cli.CLITests.test_geometry_cli_requires_opt_in) ... ok
test_interrupted_write_no_manifest (test_cli.CLITests.test_interrupted_write_no_manifest) ... ok
test_keyboard_interrupt (test_cli.CLITests.test_keyboard_interrupt) ... ok
test_output_collision_variants (test_cli.CLITests.test_output_collision_variants) ... ok
test_read_input_caps_and_regular_files (test_cli.CLITests.test_read_input_caps_and_regular_files) ... ok
test_threshold_failure_creates_no_output (test_cli.CLITests.test_threshold_failure_creates_no_output) ... ok
test_cardinals_and_poles (test_convert.ConversionTests.test_cardinals_and_poles) ... ok
test_conversion_does_not_mutate_source (test_convert.ConversionTests.test_conversion_does_not_mutate_source) ... ok
test_full_h_preserves_asymmetry (test_convert.ConversionTests.test_full_h_preserves_asymmetry) ... ok
test_grid_endpoint_counts (test_convert.ConversionTests.test_grid_endpoint_counts) ... ok
test_horizontal_reflection_only (test_convert.ConversionTests.test_horizontal_reflection_only) ... ok
test_literal_off_axis_oracles (test_convert.ConversionTests.test_literal_off_axis_oracles) ... ok
test_lowered_output_limit (test_convert.ConversionTests.test_lowered_output_limit) ... ok
test_near_pole_preserves_small_offset (test_convert.ConversionTests.test_near_pole_preserves_small_offset) ... ok
test_no_extrapolation (test_convert.ConversionTests.test_no_extrapolation) ... ok
test_nonuniform_bilinear_exact (test_convert.ConversionTests.test_nonuniform_bilinear_exact) ... ok
test_repeat_conversion_not_rescaled (test_convert.ConversionTests.test_repeat_conversion_not_rescaled) ... ok
test_seam_and_nadir_exact_duplicates (test_convert.ConversionTests.test_seam_and_nadir_exact_duplicates) ... ok
test_constant_flux (test_output.OutputTests.test_constant_flux) ... ok
test_deterministic_bytes (test_output.OutputTests.test_deterministic_bytes) ... ok
test_diagnostics_cover_reflected_nodes (test_output.OutputTests.test_diagnostics_cover_reflected_nodes) ... ok
test_emitted_file_contract (test_output.OutputTests.test_emitted_file_contract) ... ok
test_flux_overflow_rejected (test_output.OutputTests.test_flux_overflow_rejected) ... ok
test_geometry_warning_in_both_outputs (test_output.OutputTests.test_geometry_warning_in_both_outputs) ... ok
test_probe_budget_preflight (test_output.OutputTests.test_probe_budget_preflight) ... ok
test_results_are_read_only (test_output.OutputTests.test_results_are_read_only) ... ok
test_rounding_overflow_rejected (test_output.OutputTests.test_rounding_overflow_rejected) ... ok
test_threshold_uses_serialized_values (test_output.OutputTests.test_threshold_uses_serialized_values) ... ok
test_weighted_cell_against_independent_quadrature (test_output.OutputTests.test_weighted_cell_against_independent_quadrature) ... ok
test_zero_flux (test_output.OutputTests.test_zero_flux) ... ok
test_archive_is_deterministic_and_allowlisted (test_packaging.PackagingTests.test_archive_is_deterministic_and_allowlisted) ... ok
test_arrays_are_read_only (test_parser.ParserTests.test_arrays_are_read_only) ... ok
test_constructed_metadata_revalidated (test_parser.ParserTests.test_constructed_metadata_revalidated) ... ok
test_constructed_model_revalidated (test_parser.ParserTests.test_constructed_model_revalidated) ... ok
test_geometry_requires_opt_in (test_parser.ParserTests.test_geometry_requires_opt_in) ... ok
test_header_scalar_validation (test_parser.ParserTests.test_header_scalar_validation) ... ok
test_limits_before_allocation (test_parser.ParserTests.test_limits_before_allocation) ... ok
test_numeric_delimiters (test_parser.ParserTests.test_numeric_delimiters) ... ok
test_parse_header_order_and_multiplier (test_parser.ParserTests.test_parse_header_order_and_multiplier) ... ok
test_poles_record_and_normalize (test_parser.ParserTests.test_poles_record_and_normalize) ... ok
test_reject_invalid_input (test_parser.ParserTests.test_reject_invalid_input) ... ok
test_repeat_conversion_warning (test_parser.ParserTests.test_repeat_conversion_warning) ... ok
test_underflow_is_not_silent (test_parser.ParserTests.test_underflow_is_not_silent) ... ok
test_validator_scales_once (test_parser.ParserTests.test_validator_scales_once) ... ok
test_analytic_fields_refine_with_derived_bounds (test_physics.PhysicsTests.test_analytic_fields_refine_with_derived_bounds) ... ok
test_asymmetric_directional_values (test_physics.PhysicsTests.test_asymmetric_directional_values) ... ok
test_c_zero_not_assumed_peak (test_physics.PhysicsTests.test_c_zero_not_assumed_peak) ... ok
test_independent_support_has_no_production_imports (test_physics.PhysicsTests.test_independent_support_has_no_production_imports) ... ok
test_nonuniform_and_half_range_symmetric_field (test_physics.PhysicsTests.test_nonuniform_and_half_range_symmetric_field) ... ok
test_header_cannot_inject_numeric_section_delimiter (test_regressions.ReviewRegressionTests.test_header_cannot_inject_numeric_section_delimiter) ... ok
test_interrupt_after_publication_leaves_no_completion_record (test_regressions.ReviewRegressionTests.test_interrupt_after_publication_leaves_no_completion_record) ... ok
test_mutable_source_containers_cannot_enter_completed_results (test_regressions.ReviewRegressionTests.test_mutable_source_containers_cannot_enter_completed_results) ... ok
test_publication_collision_never_deletes_foreign_file (test_regressions.ReviewRegressionTests.test_publication_collision_never_deletes_foreign_file) ... ok
test_subnormal_conversion_never_silently_loses_positive_values (test_regressions.ReviewRegressionTests.test_subnormal_conversion_never_silently_loses_positive_values) ... ok

----------------------------------------------------------------------
Ran 58 tests in 5.430s

OK
```

## Python 3.13 实际输出摘要

```text

----------------------------------------------------------------------
Ran 58 tests in 5.027s

OK
```

已观察到的弃用提示：maxsplit is passed as positional argument。该提示已列入已知限制，不影响本次 58 项测试通过。

## 离线包独立解压验收

在新的临时目录解压归档，未安装依赖、未使用项目工作目录中的模块：

- Python 3.12.14：58 项测试通过；compileall 通过。
- Python 3.13.5：58 项测试通过；compileall 通过。保留上面已披露的弃用提示。
- README 四个命令均成功，输出 JSON 的 SHA-256 与实际 IES 字节一致；输入样例哈希未改变。
- 31 个归档成员，成员顺序和时间戳固定；从干净解压内容重新打包，与原归档逐字节相同。
- 归档仅含生产代码、测试、原创样例、两种许可、说明书和本验证记录，没有依赖缓存、第三方光度文件、标准全文或内部过程材料。

本次交付是可离线运行的源码包，不是公开软件发布，也不是渲染器认证或测量认证。


## 发布验证增补（2026-10-25）

本次只修改 CI、归档白名单/测试及许可证、说明文件，ies_b2c 下的配光运行代码未改变。新增归档回归测试先因缺少 CI 与完整许可证失败，再在精确添加两项白名单后通过；无关 .github 文件和私有材料仍被排除，重复目标拒绝与确定性保持不变。

Linux CPython 3.12.14、3.13.5 均通过 59/59 项全套测试。两个版本均原样执行 CI 的 shell 与内嵌 Python 命令：源码和干净解压后各运行一次全套测试及 compileall，执行说明书四个 CLI 示例，校验输入不变、每个成功目录恰有两份产物、输入/输出哈希匹配，并逐字节比较重打包结果。所有命令退出码为 0；原有 Python 3.13 弃用警告和 point 近似警告仍如实保留。

.github/workflows/ci.yml 在 push、pull_request 和手动触发时验证 Python 3.12/3.13，contents 只读、checkout 不持久化凭据。官方 actions 固定到完整提交 SHA；没有项目依赖安装、secrets、上传或发布步骤。远端 Actions 的实际成功状态必须结合对应提交查看，本节不把本地运行冒充远端运行，也不证明未测试的平台或渲染器兼容。

fixtures/CC0-1.0.txt 为 2026-10-25 从 Creative Commons 官方 https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt 下载的原始 7048 字节，SHA256 为 a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499。数据适用范围仍由 fixtures/LICENSE 说明，未扩大到第三方数据。
