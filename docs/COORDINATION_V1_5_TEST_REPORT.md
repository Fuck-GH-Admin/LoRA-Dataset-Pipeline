# V1.5 修复验收记录

本次未启动新的生产批次。旧轮次退出并保留六份已提交 Worker 结果；其余 Coordinator 作者认领、任务草稿/认领、批次与资源请求废弃。原始数据、粗标、词表和恢复脚本保留。

## 测试证据
- 27 项确定性协议回归测试全部通过（tests/test_coordination_protocol.cjs；在隔离 JS 运行环境执行真实模块）。
- 真实 GitHub 测试分支 fix/coordination-v15-recovery，虚构两页 fixture；未触发生产 Quark Action。初始发布夹具提交 9d99f6df55e84ad7eb61369648e06588e34ed060；Worker A 认领 c576f6e1c651866834bff4a799cc48672a6b5e09；同一旧 HEAD 的竞争 Worker B 提交 4649329fdfa7a9f794eb368be5d9fbefefe72969 被拒绝，分支未被覆盖。
- 人为推进测试时钟至租约过期：Worker B 接管 f22723481b0ad51fbe6c47c21a56d893e5fc0500，worker_epoch 从 1 增至 2。旧 Worker 的 progress 写入被拒绝。
- 真实 GitHub 事务保存 1/2 页测试检查点 f44b300a58065c7ca544ec830e167d633d0d4ecd，随后提交 2/2 页 fixture 6a7559c07deb483e172ac6776d4a7657cc7d285e，任务 submitted、租约 null、检查点覆盖 2/2；这些为虚构协议夹具，不是精标成绩。
- 只读验证真实旧 Actions：commit 173816bca4f515e3c04fe7e42862d8361e8c4aee 精确关联 preflight 47509642315（success，1 Artifact）与 Quark export 47509642324（success，27 Artifacts），实时元数据包括 SHA-256、size、expires_at。
- 真实新批次 Quark 下载、实际图片解码及多会话视觉标注端到端验证留给用户明确要求的下一轮重跑，本次不消耗生产批次资源。
