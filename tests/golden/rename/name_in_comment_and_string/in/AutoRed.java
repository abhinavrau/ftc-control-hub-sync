package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

// AutoRed mirrors AutoBlue across the field.
@Autonomous(name = "Auto Red")
public class AutoRed extends LinearOpMode {
    public void runOpMode() {
        telemetry.addData("opmode", "AutoRed");
    }
}
