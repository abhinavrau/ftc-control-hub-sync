package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.OpMode;
import com.qualcomm.robotcore.eventloop.opmode.TeleOp;
import org.firstinspires.ftc.teamcode.subsystems.Lift;

@TeleOp(group = "Main", name = "Tele Main")
public class TeleMain extends OpMode {
    Lift lift;
    public void init() { lift = new Lift(); }
    public void loop() { org.firstinspires.ftc.teamcode.subsystems.Lift.tick(); }
}
