# 持久记录生命周期审查

| 问题 | 证据、影响、复现及建议 |
|---|---|
| 已确认：记录没有阶段标记 | `tek_next/maintenance_journal.py::PendingJournal.seal` 只持久化身份，无法单独区分尚未调用、调用结果未知或已发生外部操作；`attempt_once` 在最后复核之前封存。11:49:57 本次未调用却留下锁定。建议设计明确的阶段和崩溃恢复证明，本轮不更改记录格式或自动解锁。 |
| 已确认：重复启动受阻 | `seal` 使用 `O_EXCL`，新实例只要看到记录就拒绝重复封存。`test_sealed_identity_survives_new_instance_and_requires_explicit_clear` 验证跨实例及手动清理。 |
| 已确认：写入或落盘失败保留锁 | `seal` 的异常路径保留可能部分写入的文件；`test_failed_write_cannot_be_mistaken_for_a_clean_state` 与 `test_fsync_failure_preserves_exclusive_lock_across_instances` 注入编码和落盘失败。建议在隔离子进程继续注入强制终止，验证实际文件系统行为。 |
| 已确认：部分输入保守锁定 | `test_dispatch_protection_failure_or_uncertain_partial_send_locks` 以假输入器模拟部分发送；结果锁定，不推定施法成功。断电、进程异常退出及系统级输入异常仍需单独验证。 |
| 已确认：审计不可写时不调用输入 | `test_log_failure_after_seal_blocks_input` 使用假输入器；诊断记录与持久文件写入之间的所有崩溃时序仍需更多覆盖。 |

本轮保留持久锁，不增加自动解锁或重试。测试结果不代表真实系统发送或游戏回执成功。
