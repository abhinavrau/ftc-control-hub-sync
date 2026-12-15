package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.OpMode;
import com.qualcomm.robotcore.eventloop.opmode.TeleOp;
import org.firstinspires.ftc.teamcode.subsystems.Restored_a1c2d3e_Lift;

@TeleOp(group = "Main", name = "Restored_a1c2d3e Tele Main")
public class Restored_a1c2d3e_TeleMain extends OpMode {
    Restored_a1c2d3e_Lift lift;
    public void init() { lift = new Restored_a1c2d3e_Lift(); }
    public void loop() { org.firstinspires.ftc.teamcode.subsystems.Restored_a1c2d3e_Lift.tick(); }
}
