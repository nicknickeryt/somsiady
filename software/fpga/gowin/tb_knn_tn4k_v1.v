// Testbench dla knn_tn4k_v1.v (Tang Nano 4K, rdzeń v1): ustawia przełączniki SW0..SW4 na kolejne
// numery zapytań i sprawdza diodę D7 (wynik = odpowiedź modelu Pythona, wpisana w ROM układu).
//
// Icarus:  iverilog -g2005 -o sim_tn4k tb_knn_tn4k_v1.v knn_tn4k_v1.v  &&  vvp sim_tn4k
// Vivado:  jak w README (top symulacji: tb_knn_tn4k_v1)

`timescale 1ns/10ps

module tb_knn_tn4k_v1;
    parameter NQ   = 32;              // wszystkie zapisane zapytania (kilka sekund w Icarus)
    parameter WAIT = 3 * (512 * 2 + 7) + 20;  // takty na zapytanie z zapasem (rdzeń v1: 1031)

    reg        clk = 0;
    reg  [7:0] sw  = 0;
    wire [6:0] seg;
    wire       com;
    wire [7:0] leds;
    wire       uart_txd;
    integer q, errors, hits;

    knn_tn4k_v1 dut (.clk(clk), .sw(sw), .seg(seg), .com(com), .leds(leds), .uart_txd(uart_txd), .uart_rxd(1'b1));

    always #18.5 clk = ~clk;              // ok. 27 MHz

    initial begin
        errors = 0;
        hits = 0;
        for (q = 0; q < NQ; q = q + 1) begin
            sw = q;
            repeat (WAIT) @(negedge clk);
            if (leds[7] !== 1'b1 || leds[4] !== 1'b0) begin
                errors = errors + 1;
                $display("zapytanie %0d: cyfra %0d, D7=%b D4=%b  <-- NIEZGODNE z modelem", q, leds[3:0], leds[7], leds[4]);
            end else
                $display("zapytanie %0d: cyfra %0d, seg=%b, trafione=%b", q, leds[3:0], seg, leds[6]);
            hits = hits + leds[6];
        end
        if (errors == 0) $display("WYNIK: OK - %0d/%0d zgodnych z modelem, %0d trafionych", NQ, NQ, hits);
        else             $display("WYNIK: BLAD - %0d z %0d niezgodnych", errors, NQ);
        $finish;
    end
endmodule
