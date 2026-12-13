# Same-input denominator witness

Added at the user's request while the primary experiment ran, before secondary ARC scoring. This is a separate mechanistic check, not an additional quality-selection rule.

On the exact primary native pinned-layer-4 model, pass the neutral sentence `The sun is bright and the book is on the table.` once through the decoder and capture the FFN down-projection input at layer 4. Apply the native writer and a copy with only its seven original zero-gamma rows restored to that SAME captured input. Verify that all nonzero pre-norm coordinates and all gamma-times-activation numerators are bit-identical. Record the RMS denominators and the actual Hugging Face postnorm outputs, their ratio relation, finiteness and token IDs. No generated text or model-wide equivalence of intervention efficacy is inferred from this local identity.
