package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

@Autonomous(group = "Lift (tests)", name = "Restored_a1c2d3e Auto (Red) \"Lift\"")
public class Restored_a1c2d3e_AutoRed extends LinearOpMode {
    Restored_a1c2d3e_Lift lift;
    String help = """
        Lift goes up (AutoRed)
        """;

    public void runOpMode() {
        lift = new Restored_a1c2d3e_Lift(hardwareMap); /* uses Restored_a1c2d3e_Lift */
        telemetry.addData("Lift", ")");
    }
}
