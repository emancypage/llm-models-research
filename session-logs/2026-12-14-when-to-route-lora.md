# Routing and splitting study log

## 14 December 2026

- The 9 December study compared three specialists with a larger model. This study asks a distinct question about bypassing an adapter and separating independent requests. We reused the saved answers.
- Before computing the replay, fixed three routing policies, paired controls, completion-token accounting and a bootstrap that groups repeated source questions. The earlier domain outcomes were already known. Treat this as hypothesis generation.
- The standalone thinking subsamples were drawn separately. Restrict split estimates to the complete core run. Preserve the partial 14B pilot and all original scores without modification.
- Verified 5,832 core requests and 1,500 matched requests against source generations. Retained only IDs, answer flags and completion counts. The complete set of original correctness flags matched the source hash. The 4B model index reported 8,044,936,192 weight bytes.
- The split comparison used 1,602 distinct component questions and 702 connected groups. The 47 additional pairs over split 14B came from two law combinations and a deficit on math–medicine. This motivates a prospective test with a frozen domain mix and an actual splitter.
- Reported the unclosed-thinking sensitivity separately and kept the 13 December math adapter outside the full 9 December sample. Published architectures and candidate datasets serve as references only.
