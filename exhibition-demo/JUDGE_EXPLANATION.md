# One-minute judge explanation

"Q-SHIFT is about decoding quantum errors. A surface code spreads one bit over
many qubits. Checks around the qubits raise alarms when something goes wrong,
without reading the stored bit, and a decoder reads the alarms to pick the fix.

"Real chips also suffer bursts, where one event flips several qubits at once.
Standard matching decoders explain alarms in pairs, so bursts fool them. We
tested a decoder called BP+OSD that reads the full error model instead.

"On a simulated distance-5 code with bursts, in a frozen, pre-registered study
of 600,048 fresh shots, BP+OSD made 64.8% fewer logical errors than the
strongest standard decoder we could build, tuned correlated PyMatching (95%
confidence interval 61.2 to 68.4%). It won every frozen distance-5 test, by 21%
to 94%.

"The live run on this laptop races all three decoders on the same fresh shots.
Small runs wobble, so the frozen study is the number to quote. Limits: this is
simulation only, there was no gain yet at distance 7, and our 95% target was
reached at 94.0%, so not met."

The click-a-qubit board is a deterministic distance-3 teaching model, decoded
by PyMatching; it is not a sampled research shot.
