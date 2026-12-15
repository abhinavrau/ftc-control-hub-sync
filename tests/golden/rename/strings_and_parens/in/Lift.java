package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.HardwareMap;

public class Lift {
    private final DcMotor motor;
    public static final char TAG = 'L';

    public Lift(HardwareMap hw) {
        motor = hw.get(DcMotor.class, "Lift");
    }
}
