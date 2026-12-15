package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

@Autonomous(name="Restored_a1c2d3e AutoBlue")
public class Restored_a1c2d3e_AutoBlue extends LinearOpMode {
    private Restored_a1c2d3e_DriveSubsystem drive;

    @Override
    public void runOpMode() {
        drive = new Restored_a1c2d3e_DriveSubsystem(hardwareMap);
        Restored_a1c2d3e_DriveSubsystem.resetHeading();
        waitForStart();
        drive.forward(Restored_a1c2d3e_DriveSubsystem.TILE_INCHES);
    }
}
