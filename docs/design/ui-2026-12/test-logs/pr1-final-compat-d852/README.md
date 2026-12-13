# d852兼容性收尾证据

candidate-update.json与update-admission.log对应实际候选更新、备份和14项HTTP检查，非AA2.8实机通过证明。两份migration fixture是删除自己已PASS一次性测试克隆前保存的合成数据，非生产数据；cleanup JSON记录范围，不属于本轮重新跑迁移测试。旧库原始测试/恢复证据仍保留。

windows-round2-receipt.json为收件原字节校验，原件仍在指定交接目录；未复制敏感客户端原件到公开Git。browser-launch-failures-transcription.json明确为工具回执转录，不能冒充原始Guard日志或浏览器页面结果。scripts保存实际使用脚本；其中私有环境/凭据文件路径不包含值，私有文件没有入库。

统一Node24.21.0、Python3.12.16、TZ=Asia/Shanghai。生产没有访问或更改。Web/Server候选均d852；Windows Connector精确构建尚未证明。
