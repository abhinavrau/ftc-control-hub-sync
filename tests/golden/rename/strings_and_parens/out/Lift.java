package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.HardwareMap;

public class Restored_a1c2d3e_Lift {
    private final DcMotor motor;
    public static final char TAG = 'L';

    public Restored_a1c2d3e_Lift(HardwareMap hw) {
        motor = hw.get(DcMotor.class, "Lift");
    }
}
