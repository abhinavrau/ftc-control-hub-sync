package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

@Autonomous(name="AutoBlue")
public class AutoBlue extends LinearOpMode {
    private DriveSubsystem drive;

    @Override
    public void runOpMode() {
        drive = new DriveSubsystem(hardwareMap);
        DriveSubsystem.resetHeading();
        waitForStart();
        drive.forward(DriveSubsystem.TILE_INCHES);
    }
}
