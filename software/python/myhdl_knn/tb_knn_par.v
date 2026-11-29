// Testbench dla knn_p<P>.v (warianty v1/v2 z knn_par.py): te same zapytania co w testach
// Pythona, porównanie bit w bit z odpowiedziami modelu (expected.mem).
//
// Pliki obok: queries.mem, expected.mem  ->  py gen_tb_data.py;  knn_p<P>.v  ->  py knn_par.py
// Moduł wybiera makro DUT (domyślnie knn_p1):
//   iverilog -g2005 -DDUT=knn_p4 -o sim tb_knn_par.v knn_p4.v && vvp sim
// Domyślnie wszystkie 360 zapytań (1 zapytanie to 1443 takty przy P = 1, 189 przy P = 8).
//
// Wynik na konsoli, na końcu jedna linia:  WYNIK: OK ...  albo  WYNIK: BLAD ...

`timescale 1ns/10ps

`ifndef DUT
`define DUT knn_p1
`endif

module tb_knn_par;
    parameter NQ      = 360;           // liczba zapytań do sprawdzenia (max 360)
    parameter NQ_FILE = 360;           // liczba linii w plikach .mem
    parameter WORD    = 320;           // 64 piksele x 5 bitów
    parameter TIMEOUT = 5000;          // takty na jedno zapytanie, zanim uznamy, że układ stoi

    reg              clk = 0;
    reg              rst = 1;
    reg              start = 0;
    reg  [WORD-1:0]  query = 0;
    wire             done;
    wire [3:0]       digit;

    reg  [WORD-1:0]  queries  [0:NQ_FILE-1];
    reg  [3:0]       expected [0:NQ_FILE-1];

    integer q, n, errors, cycles, first_cycles;

    `DUT dut (
        .clk(clk), .rst(rst), .start(start),
        .query(query), .done(done), .digit(digit)
    );

    always #5 clk = ~clk;              // 100 MHz w symulacji (okres 10 ns)

    initial begin
        $readmemh("queries.mem", queries);
        $readmemh("expected.mem", expected);
        if (^queries[0] === 1'bx || ^expected[0] === 1'bx) begin
            $display("WYNIK: BLAD - nie wczytano queries.mem / expected.mem (py gen_tb_data.py)");
            $finish;
        end

        errors = 0;
        first_cycles = 0;
        repeat (2) @(negedge clk);     // reset synchroniczny: 2 takty
        rst = 0;

        for (q = 0; q < NQ; q = q + 1) begin
            @(negedge clk);            // pobudzenia na zboczu opadającym (jak w LAB-myhdl)
            query = queries[q];
            start = 1;
            @(negedge clk);
            start = 0;
            cycles = 1;
            while (done !== 1'b1 && cycles < TIMEOUT) begin   // znacznik done, bez zakładania opóźnienia
                @(negedge clk);
                cycles = cycles + 1;
            end
            if (done !== 1'b1) begin
                $display("zapytanie %0d: brak done po %0d taktach", q, cycles);
                $display("WYNIK: BLAD - uklad stoi");
                $finish;
            end
            if (q == 0) first_cycles = cycles;
            if (digit !== expected[q]) begin
                errors = errors + 1;
                $display("zapytanie %0d: uklad %0d, model %0d  <-- ROZNICA", q, digit, expected[q]);
            end else begin
                $display("zapytanie %0d: %0d (zgodnie), %0d taktow", q, digit, cycles);
            end
        end

        if (errors == 0)
            $display("WYNIK: OK - %0d/%0d zapytan zgodnych bit w bit z modelem, %0d taktow na zapytanie",
                     NQ, NQ, first_cycles);
        else
            $display("WYNIK: BLAD - %0d z %0d zapytan niezgodnych z modelem", errors, NQ);
        $finish;
    end
endmodule
