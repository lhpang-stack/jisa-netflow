# 两主域确认语义家族封闭容量审计

> 只读原始归档；未加载模型或分数，未物化确认数据。

## nf_cse_cic_ids2018_v2

| 语义家族 | 来源标签 | 审计模式 | 精确 | 二元无歧义 | 家族封闭 | 家族外攻击冲突 | 支持200 |
|---|---|---:|---|---:|---:|---:|---|
| Web application | Brute Force -Web, Brute Force -XSS, SQL Injection | 2,630 | 是 | 2,630 | 407 | 2,223 | 是 |
| DDOS attack-LOIC-UDP | DDOS attack-LOIC-UDP | 1,852 | 是 | 1,852 | 1,852 | 0 | 是 |
| DoS attacks-Slowloris | DoS attacks-Slowloris | 9,025 | 是 | 9,025 | 9,025 | 0 | 是 |
| DoS attacks-SlowHTTPTest | DoS attacks-SlowHTTPTest | 13,489 | 是 | 13,489 | 13,489 | 0 | 是 |
| DDOS attack-HOIC | DDOS attack-HOIC | 20,000 | 否（下界） | 20,000 | 19,960 | 40 | 是 |
| Benign | Benign | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| Bot | Bot | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| DDoS attacks-LOIC-HTTP | DDoS attacks-LOIC-HTTP | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| DoS attacks-GoldenEye | DoS attacks-GoldenEye | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| DoS attacks-Hulk | DoS attacks-Hulk | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| FTP-BruteForce | FTP-BruteForce | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| Infilteration | Infilteration | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| SSH-Bruteforce | SSH-Bruteforce | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |

## nf_ton_iot_v2

| 语义家族 | 来源标签 | 审计模式 | 精确 | 二元无歧义 | 家族封闭 | 家族外攻击冲突 | 支持200 |
|---|---|---:|---|---:|---:|---:|---|
| ransomware | ransomware | 3,121 | 是 | 3,121 | 3,121 | 0 | 是 |
| mitm | mitm | 7,438 | 是 | 7,438 | 7,438 | 0 | 是 |
| backdoor | backdoor | 15,872 | 是 | 15,872 | 15,872 | 0 | 是 |
| Benign | Benign | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| ddos | ddos | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| dos | dos | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| injection | injection | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| password | password | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| scanning | scanning | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |
| xss | xss | 20,000 | 否（下界） | 20,000 | 20,000 | 0 | 是 |

