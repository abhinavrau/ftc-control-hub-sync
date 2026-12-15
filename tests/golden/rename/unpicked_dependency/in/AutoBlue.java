package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

@Autonomous(name = "Auto Blue")
public class AutoBlue extends LinearOpMode {
    DriveSubsystem drive;
    public void runOpMode() { drive = new DriveSubsystem(hardwareMap); }
}
