# Calculation and data troubleshooting

Inspect the returned scientific result and its status before changing settings.
A terminal structure is not necessarily converged.

```python
if not relaxation.converged:
    raise RuntimeError(relaxation.termination_reason)
```

| Symptom | Check | Continue with |
|---|---|---|
| Calculator cannot be created | Provider installation, model name, device, supported elements, and external model files. | [Calculator support](calculator-support.md) |
| Bulk optimization fails or is unconverged | Starting cell, optimizer space, force/stress support, and `BulkOptimizationResult.termination_reason`. | [Materials](../use/materials.md) |
| Interface relaxation is unconverged | Starting geometry, maximum steps, force threshold, calculator, and `converged`. Do not use a nonconverged result as a relaxed reference. | [Relax and evaluate](../use/relax-evaluate.md) |
| Raw energy is unavailable | Confirm a completed evaluation for the exact structure and calculator. Raw total energy is not an interfacial quantity. | [Energetics](../understand/energetics.md) |
| Reference calculation is rejected | Compare calculator identity, interface target, area, contact geometry, relaxation, and convention. | [Energy references](../understand/energetics.md) |
| Dataset validation fails | Inspect the validation report, exact source samples, features, units, and leakage groups. | [Datasets and campaigns](../use/datasets-campaigns.md) |

Technical calculator availability does not establish scientific suitability.
Preserve external potential files and environment information needed to repeat
calculations. Snapshot identities bind CALM's declared inputs and evidence, not
unavailable external files.
