# Amendment A1 (proposed; made during the build, before any index was computed)

Overrides section 6 of `PROTOCOL_ADAPT1.md`, checks only. No measure, class, grid, cut-off or reading changes. Running ADAPT1 stage 1 accepts it.

1. **Toy.** "4-detector toy at n = 40, exact multinomial enumeration" needs about 10¹² count vectors. Replaced by a 3-detector, 3-class toy at n = 20: all 888,030 count vectors. The rule (within a factor of 2 where the exact chance exceeds 10⁻³) is unchanged; it compares the chance that one rival beats the own candidate, and the union bound against the exact chance of a wrong class. The toy is fixed in the test file.
2. **Pair score.** Real classes' pair values are stage 1 quantities, so the check on 20 real triples runs inside `run`, before any result is written; the build uses random models and the bank states.
3. **Limit check** uses the four bank states as the classes, so that the build computes no index for an unknown class.
