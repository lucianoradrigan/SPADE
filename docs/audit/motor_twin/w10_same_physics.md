# W10: the wait of the detector does not change the motor (AI-N89)

**SIMULATED.** Command: `python -m experiments.motor_twin.w10_same_physics --before <worktree of dev 2a2e8f5>` · code at `c232098+uncommitted` · data: [`w10_same_physics.json`](w10_same_physics.json)

30 of 30 runs (ten operating modes, three set-ups, 20 s each) have the same lowest, mean and highest value of the 16 recorded signals of the motor and the drive in every stretch (all but the score of the detector), bit by bit, before and after the change: **pass**.

Engine before `93066bd2dc1c6f84`, after `ead3fdc02e25f4a7`. So the criteria K1 to K13, measured with the earlier engine, hold for the motor, the bench and the controller; what the detector says was measured again (K18).
