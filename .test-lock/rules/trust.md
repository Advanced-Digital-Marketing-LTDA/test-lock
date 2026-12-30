# What a pass proves

- R-trust-1: A run passes only when every test on the base branch is reported as run and passed.
- R-trust-2: A change to product code passes only when breaks were made and enough of them were caught.
- R-trust-3: A run passes only when its lockfiles match the commit tested and its built files did not change during the tests.
- R-trust-4: Only a failing test counts as catching a break.
- R-trust-5: Hook calls made at once each keep what they recorded, and none fails because of another.
