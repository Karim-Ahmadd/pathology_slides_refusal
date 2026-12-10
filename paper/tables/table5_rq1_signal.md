Table 5. RQ1 signal test (patient track, v2.3 splits): r₂ and r₃ vs r₁ on AUROC, FNIR@FPIR 5% and AURC; 'better' / 'worse' = Wilcoxon p < 0.05 over the 10 splits and a 95% patient-bootstrap CI excluding 0.

| Encoder | Level | Score vs r₁ | AUROC | FNIR@FPIR 5% | AURC | Signal met (better on ≥1, worse on none) |
|---|---|---|---|---|---|---|
| CONCHv1.5 | far | r₂ | worse | worse | worse | no |
| CONCHv1.5 | far | r₃ | better | n.s. | n.s. | yes |
| CONCHv1.5 | near | r₂ | worse | n.s. | n.s. | no |
| CONCHv1.5 | near | r₃ | n.s. | worse | worse | no |
| CONCHv1.5 | very_near | r₂ | n.s. | worse | n.s. | no |
| CONCHv1.5 | very_near | r₃ | n.s. | worse | worse | no |
| ResNet-50 | far | r₂ | n.s. | better | better | yes |
| ResNet-50 | far | r₃ | better | better | better | yes |
| ResNet-50 | near | r₂ | n.s. | better | better | yes |
| ResNet-50 | near | r₃ | n.s. | better | better | yes |
| ResNet-50 | very_near | r₂ | n.s. | better | better | yes |
| ResNet-50 | very_near | r₃ | n.s. | better | better | yes |
| UNI2-h | far | r₂ | worse | worse | worse | no |
| UNI2-h | far | r₃ | worse | n.s. | worse | no |
| UNI2-h | near | r₂ | worse | n.s. | n.s. | no |
| UNI2-h | near | r₃ | worse | n.s. | worse | no |
| UNI2-h | very_near | r₂ | worse | worse | worse | no |
| UNI2-h | very_near | r₃ | worse | worse | worse | no |
| Virchow2 | far | r₂ | worse | worse | worse | no |
| Virchow2 | far | r₃ | worse | n.s. | n.s. | no |
| Virchow2 | near | r₂ | n.s. | better | better | yes |
| Virchow2 | near | r₃ | better | n.s. | n.s. | yes |
| Virchow2 | very_near | r₂ | worse | n.s. | n.s. | no |
| Virchow2 | very_near | r₃ | n.s. | worse | n.s. | no |
