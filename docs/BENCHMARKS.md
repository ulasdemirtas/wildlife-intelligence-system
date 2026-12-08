# Engineering Benchmarks

## AI Model Evaluation

| Metric | Result |
|---|---:|
| Dataset images | 16372 |
| Training images | 13076 |
| Validation images | 1629 |
| Test images | 1667 |
| Classes | 10 |
| Training epochs | 100 |
| Training duration | 25.36 hours |
| Test precision | 0.976 |
| Test recall | 0.972 |
| Test mAP50 | 0.984 |
| Test mAP50-95 | 0.864 |
| BlackBear recall | 0.981 |
| BlackBear mAP50 | 0.986 |

## Cross-Core Queue Diagnostics

| Metric | Result |
|---|---:|
| Submitted jobs | 100 |
| Received jobs | 100 |
| Payload processed | 13107200 bytes |
| Intentional queue timeouts | 1 |
| Unexpected submission failures | 0 |
| Payload corruption | 0 |
| Duration | 8.13051 seconds |
| PSRAM before | 4192024 bytes |
| PSRAM after | 4192024 bytes |

## Integrated Firmware

| Metric | Result |
|---|---:|
| Sequential burst duration | 5.032 seconds |
| Concurrent burst duration | 4.031 seconds |
| Burst duration reduction | 19.9 percent |
| Throughput improvement | 24.8 percent |
| Concurrent throughput | 0.744 images/sec |
| Integrated accepted uploads | 11/11 observed |

The performance comparison was observational.
Network conditions were not identical.

## Multi-Camera Integration

| Metric | Result |
|---|---:|
| Concurrent software workers | 2 |
| Accepted uploads | 4/4 |
| Completed inference jobs | 4/4 |
| Batch ingestion duration | 327 ms |
| Average upload latency | 145 ms |
| BlackBear demonstration | 5/5 |
| Mean detection confidence | 91.77 percent |

The black bear demonstration used prerecorded test
dataset images. Confidence scores do not constitute
a measurement of real-world detection accuracy.
