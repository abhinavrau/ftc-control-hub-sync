package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.hardware.HardwareMap;

public class DriveSubsystem {
    public static final double TILE_INCHES = 24.0;
    private static DriveSubsystem last;

    public DriveSubsystem(HardwareMap hw) {
        last = this;
    }

    public static void resetHeading() {}

    public void forward(double inches) {}

    // Not a reference: MyDriveSubsystemHelper, DriveSubsystems, DriveSubsystem2
}
