// kNN na Tang Nano 4K z obrazem HDMI 640x480@60 (DVI). Rdzeń: knn_hdmi_core.v (z hdmi_hw.py, MyHDL).
// Tu tylko prymitywy Gowin, których nie da się opisać w MyHDL:
//   PLLVR      27 MHz -> 126 MHz (zegar szeregowy x5; OSER10 nadaje 2 bity na takt = 252 Mb/s)
//   CLKDIV /5  126 MHz -> 25,2 MHz (zegar piksela; VGA 640x480@60 wymaga 25,175 MHz, różnica 0,1%)
//   OSER10     słowo TMDS 10 b na takt piksela -> strumień bitów, bit 0 pierwszy
//   TLVDS_OBUF wyjście różnicowe (prawdziwe LVDS, bank 2 = 2,5 V) na parę pinów HDMI
// Piny HDMI (27-32, 34, 35) to na płytce testowej piny przycisków SW0-SW7: w tej wersji
// przyciski płytki testowej nie są używane. Zapytanie: przyciski S1/S2 na module (piny 14, 15).

module knn_hdmi_top (
    input        clk,          // 27 MHz, pin 45
    input  [1:0] key_n,        // S1 (14) = następne, S2 (15) = poprzednie zapytanie, aktywne 0
    output [6:0] seg,
    output       com,
    output [7:0] leds,
    output       uart_txd,     // pin 46
    input        uart_rxd,     // pin 44
    output       tmds_clk_p,
    output       tmds_clk_n,
    output [2:0] tmds_d_p,     // 0 = niebieski (+ hsync/vsync), 1 = zielony, 2 = czerwony
    output [2:0] tmds_d_n
);
    wire clk5x, pll_lock, pclk;

    PLLVR #(
        .FCLKIN("27"),
        .DYN_IDIV_SEL("false"), .IDIV_SEL(2),       // 27 / 3 = 9 MHz
        .DYN_FBDIV_SEL("false"), .FBDIV_SEL(13),    // 9 * 14 = 126 MHz
        .DYN_ODIV_SEL("false"), .ODIV_SEL(4),       // VCO = 126 * 4 = 504 MHz
        .PSDA_SEL("0000"), .DYN_DA_EN("false"), .DUTYDA_SEL("1000"),
        .CLKOUT_FT_DIR(1'b1), .CLKOUTP_FT_DIR(1'b1),
        .CLKOUT_DLY_STEP(0), .CLKOUTP_DLY_STEP(0),
        .CLKFB_SEL("internal"),
        .CLKOUT_BYPASS("false"), .CLKOUTP_BYPASS("false"), .CLKOUTD_BYPASS("false"),
        .DYN_SDIV_SEL(2), .CLKOUTD_SRC("CLKOUT"), .CLKOUTD3_SRC("CLKOUT"),
        .DEVICE("GW1NS-4")
    ) pll (
        .CLKOUT(clk5x), .LOCK(pll_lock), .CLKOUTP(), .CLKOUTD(), .CLKOUTD3(),
        .RESET(1'b0), .RESET_P(1'b0), .CLKIN(clk), .CLKFB(1'b0),
        .FBDSEL(6'b0), .IDSEL(6'b0), .ODSEL(6'b0),
        .PSDA(4'b0), .DUTYDA(4'b0), .FDLY(4'b0), .VREN(1'b1)
    );

    CLKDIV #(.DIV_MODE("5"), .GSREN("false")) pdiv (
        .HCLKIN(clk5x), .RESETN(pll_lock), .CALIB(1'b0), .CLKOUT(pclk)
    );

    wire [9:0] tmds_r, tmds_g, tmds_b;

    knn_hdmi_core core (
        .clk(clk), .pclk(pclk), .key_n(key_n),
        .seg(seg), .com(com), .leds(leds),
        .uart_txd(uart_txd), .uart_rxd(uart_rxd),
        .tmds_r(tmds_r), .tmds_g(tmds_g), .tmds_b(tmds_b)
    );

    // 4 tory: zegar (wzór 0000011111 = jeden okres zegara piksela) i 3 kolory
    wire [9:0] lane [0:3];
    assign lane[0] = tmds_b;
    assign lane[1] = tmds_g;
    assign lane[2] = tmds_r;
    assign lane[3] = 10'b0000011111;

    wire [3:0] ser;
    genvar i;
    generate
        for (i = 0; i < 4; i = i + 1) begin : lanes
            OSER10 #(.GSREN("false"), .LSREN("true")) ser10 (
                .Q(ser[i]),
                .D0(lane[i][0]), .D1(lane[i][1]), .D2(lane[i][2]), .D3(lane[i][3]), .D4(lane[i][4]),
                .D5(lane[i][5]), .D6(lane[i][6]), .D7(lane[i][7]), .D8(lane[i][8]), .D9(lane[i][9]),
                .PCLK(pclk), .FCLK(clk5x), .RESET(~pll_lock)
            );
        end
    endgenerate

    TLVDS_OBUF buf_d0 (.I(ser[0]), .O(tmds_d_p[0]), .OB(tmds_d_n[0]));
    TLVDS_OBUF buf_d1 (.I(ser[1]), .O(tmds_d_p[1]), .OB(tmds_d_n[1]));
    TLVDS_OBUF buf_d2 (.I(ser[2]), .O(tmds_d_p[2]), .OB(tmds_d_n[2]));
    TLVDS_OBUF buf_ck (.I(ser[3]), .O(tmds_clk_p), .OB(tmds_clk_n));
endmodule
