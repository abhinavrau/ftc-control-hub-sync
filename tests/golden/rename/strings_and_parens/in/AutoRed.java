package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

@Autonomous(group = "Lift (tests)", name = "Auto (Red) \"Lift\"")
public class AutoRed extends LinearOpMode {
    Lift lift;
    String help = """
        Lift goes up (AutoRed)
        """;

    public void runOpMode() {
        lift = new Lift(hardwareMap); /* uses Lift */
        telemetry.addData("Lift", ")");
    }
}
