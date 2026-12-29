"""Torque control of an AC motor (PMSM) with MPC, DRL and FOC under one cost function.

Two pairs that decide over the same inputs: FCS-MPC and DQN choose one of the eight switching states of the inverter;
CCS-MPC and PPO give a voltage vector to its modulator. All of them minimize the same stage cost (``objective``), on the
same drive (``plant``), whose motor and inverter are commercial parts with published values
(``configs/ac_drive/brusa_hsm16_skiip.yaml``). Everything is simulated.
"""
