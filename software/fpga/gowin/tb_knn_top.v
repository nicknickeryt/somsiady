// Testbench dla knn_top.v: zapytania wysyłane bajt po bajcie przez UART (RX),
// odpowiedź odbierana z TX i porównywana z modelem (expected.mem).
//
// Pliki obok: queries.mem, expected.mem (kopie z software/python/myhdl_knn, py gen_tb_data.py)
// Parametry: NQ - liczba zapytań, DIV - takty na bit UART (27 MHz / 115200 = 234).
//
// Icarus:  iverilog -g2005 -o sim_top tb_knn_top.v knn_top.v  &&  vvp sim_top

`timescale 1ns/10ps

module tb_knn_top;
    parameter NQ      = 3;
    parameter NQ_FILE = 360;
    parameter DIV     = 234;
    parameter PIXB    = 5;

    reg        clk = 0;
    reg        rx  = 1;
    wire       tx;
    wire [7:0] seg;
    wire [3:0] dig;
    wire [5:0] leds;

    reg [64*PIXB-1:0] queries  [0:NQ_FILE-1];
    reg [3:0]         expected [0:NQ_FILE-1];

    integer q, j, b, errors;
    reg [7:0] reply;

    knn_top dut (.clk(clk), .uart_rx_pin(rx), .uart_tx_pin(tx),
                 .seg(seg), .dig(dig), .leds(leds));

    always #18.5 clk = ~clk;          // ok. 27 MHz

    task send_byte(input [7:0] v);
        integer i;
        begin
            rx = 0; repeat (DIV) @(negedge clk);              // start
            for (i = 0; i < 8; i = i + 1) begin
                rx = v[i]; repeat (DIV) @(negedge clk);
            end
            rx = 1; repeat (DIV) @(negedge clk);              // stop
        end
    endtask

    task recv_byte(output [7:0] v);
        integer i;
        begin
            while (tx !== 1'b0) @(negedge clk);              // bit startu
            repeat (DIV / 2) @(negedge clk);
            for (i = 0; i < 8; i = i + 1) begin
                repeat (DIV) @(negedge clk);
                v[i] = tx;
            end
            repeat (DIV) @(negedge clk);
        end
    endtask

    initial begin
        $readmemh("queries.mem", queries);
        $readmemh("expected.mem", expected);
        errors = 0;
        repeat (40) @(negedge clk);                          // reset po włączeniu
        for (q = 0; q < NQ; q = q + 1) begin
            send_byte(8'hFF);
            for (j = 0; j < 64; j = j + 1) begin
                b = (queries[q] >> (PIXB * j)) & ((1 << PIXB) - 1);
                send_byte(b[7:0]);
            end
            recv_byte(reply);
            if (reply !== 8'h30 + expected[q]) begin
                errors = errors + 1;
                $display("zapytanie %0d: plytka '%c', model %0d  <-- ROZNICA", q, reply, expected[q]);
            end else
                $display("zapytanie %0d: '%c' (zgodnie), seg=%b leds=%b", q, reply, seg, leds);
        end
        if (errors == 0) $display("WYNIK: OK - %0d/%0d odpowiedzi z UART zgodnych z modelem", NQ, NQ);
        else             $display("WYNIK: BLAD - %0d z %0d niezgodnych", errors, NQ);
        $finish;
    end
endmodule
