# MMLU with unlabelled answer options

This evaluation set contains 1,418 English multiple-choice questions from the [MMLU benchmark](https://github.com/hendrycks/test). Each prompt presents the original options on separate lines, without letter or number labels, and asks the model to generate the text of the correct option.

## Source and selection

The source is the [`cais/mmlu` test split at revision `c30699e`](https://huggingface.co/datasets/cais/mmlu/tree/c30699e8356da336a370243923dbaf21066bb9fe). We took every tenth test item in each of the 57 subjects, starting at index zero. From the 1,430 selected items, we excluded five with incomplete source statements and seven that could not be scored reliably in this format. Two retained items have letter references expanded to the full option text. The manifest records the exclusions and rewrites by item identifier.

## Using the dataset

Read `mmlu-option-text-test.jsonl` as one JSON record per line.

| Field | Meaning |
| --- | --- |
| `item_id` | Subject and zero-based index in the source test split for that subject |
| `subject` | MMLU subject |
| `question`, `choices` | Question and options in their original order |
| `prompt` | Complete user message to send to the model |
| `answer`, `answer_text` | Zero-based index of the reference option and its text |

Send only `prompt` to the model. Compare its reply with the complete option text. A scoring protocol can accept unambiguous exact matches after normalizing whitespace and trailing punctuation, and use blinded semantic review for paraphrases. Record the protocol used and the number of items scored. For paired comparisons, use the same item identifiers, prompt text and decoding settings for each model condition.

Reported scores apply to this generated-answer format and the released subset. The conventional MMLU benchmark uses a different response format and scoring protocol.

## Attribution and license

The source questions come from *Measuring Massive Multitask Language Understanding* by Dan Hendrycks and colleagues. Cite the [original paper](https://arxiv.org/abs/2009.03300) when using this dataset. The source copyright and MIT license are included in [LICENSE](LICENSE).
