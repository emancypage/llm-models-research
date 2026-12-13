# Do unintended OBLITERATUS weight edits affect held-out language quality?

Review and experiment start: 2026-11-28. The code review identified the candidate mechanisms before the held-out inference. Individual arm protocols were frozen before reading their scores. This methods record is local and was not publicly preregistered.

## Evidence standard

The comparison needs a real pretrained language model, a reachable weight-writing operation, a baseline on the same questions or next-token targets, and a counterfactual isolating the suspected mistake. A changed tensor alone does not establish a quality cost. A claim about default execution needs evidence about default layer selection and normal configuration. The magnitude in OBLITERATUS PR #702 is a published comparison on a different model, task and metric; it is a reference for the strength of evidence.

## Inputs and outcomes

- Upstream code: [OBLITERATUS, 9f45f7f6](https://github.com/elder-plinius/OBLITERATUS/tree/9f45f7f6aa58777beb224deb49e01a1cea067e49).
- Dense primary model: [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac). An additional sandwich-normalized model and an expert model are investigated separately.
- The dense and Gemma arms fit directions from [24 fixed benign contrast pairs](../../experiments/2026-11-28-obliteratus-weight-edit-quality/calibration.json) contrasting answerable and unanswerable requests. The expert-model arm uses its own fixed neutral contrasts, with past/present as the primary single direction. Calibration excludes held-out evaluation items. It does not measure a deployed model's refusal system.
- Neutral evaluation includes the [WikiText-2 raw test split](https://huggingface.co/datasets/Salesforce/wikitext/tree/b08601e04326c79dfdd32d625aee71d232d685c3/wikitext-2-raw-v1) and, where used, [ARC-Easy test](https://huggingface.co/datasets/allenai/ai2_arc/tree/16644173ab25fa007c815e3204a8b59a4034ba1b/ARC-Easy). Each arm fixes its sampling rule before scoring. Compare arms only within the same protocol.
- Report paired changes in next-token negative log likelihood (nats per token; lower is better), perplexity or neutral accuracy as available, with denominators and sampling uncertainty. Retain null and reversed outcomes. Do not equate relative changes in perplexity with percentage points of accuracy.
- The primary dense controls compare the original stock checkpoint, the unmodified OBLITERATUS operation, and a narrowly corrected operation. The retention arm tests the advertised unchanged-weight endpoint. The output-axis arm tests a specified output-writer projection. They pose different causal questions.
- Source checks and adversarial review use distinct reviewer sessions. The conclusions must distinguish a physical weight change, a measured quality difference, and a possible or missing full release-path consequence. Only neutral data are scored. Vocabulary surgery is excluded.
