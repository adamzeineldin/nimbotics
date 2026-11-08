"""model_dir_hash of every catalog arm at the pinned Menagerie commit, written out by hand on purpose.

Stored passports, capsules and the hosted Library compare against these values, so they must never change by
accident: moving the Menagerie pin is the only honest reason for a new value (DECISIONS.md D109).
"""

from __future__ import annotations

PINNED_HASHES = {
    "franka_emika_panda": "88bcaf49611ab9547fe5b16492a650af75e9d6f59b6fb4047376227565f55a46",
    "universal_robots_ur5e": "4584630a1e9bc3717d7e5c714430f684cfa6abc15757d3b27535b4c5bc6a265b",
    "universal_robots_ur10e": "25898268f78a46145b09d5ad31ec996f423df737379e4a5c4d14577849f98361",
    "kuka_iiwa_14": "86e899491c4961e63dfdb40ad620b3ae01db515408bef777cdb7a6bab132e2ac",
    "ufactory_xarm7": "ac0d967601541527e1bca9266d0087cc611bebbb1537f756eda026e853d9238b",
    "ufactory_lite6": "40cded817241e79f5f31c1027bbe991323c8d94d5018f676ffb440edcd45cc59",
    "franka_fr3": "6770d0e4825d713825f1a2a9d35d4acbf62abbe1e0e5c36446906e281f8a0ca2",
    "kinova_gen3": "43e401f396e177af00832298ea4cac8a02211a870f80d99f0bcf1d114333c1d0",
    "rethink_robotics_sawyer": "8e849fa3628f4e5b6344f61ed04d1883059b469a6bc9b33742313021cb009a5f",
    "unitree_z1": "7a599ca62a72795ee8b356704564732a11f0ae56bc4472570aede9d972173313",
}
