from AlgorithmImports import *

class SleepySkyBluePenguin(QCAlgorithm):

    def initialize(self): 
        self.set_start_date(2010, 1, 1)
        self.set_end_date(2024, 1, 1)
        self.set_cash(100000)
        self.ticker0 = self.add_equity("SPY", Resolution.MINUTE) 
        
        # Warm-up (720 reicht für unseren 12h Indikator)
        self.set_warm_up(TimeSpan.FromHours(500))  

        # Define EMAs
        self.averages = {
            'EMA13': self.ema(self.ticker0.Symbol, 13),
            'EMA25': self.ema(self.ticker0.Symbol, 25),
            'EMA30': self.ema(self.ticker0.Symbol, 30),
            'EMA200': self.ema(self.ticker0.Symbol, 200)
        }

        self.ema_13 = self.averages['EMA13']
        self.ema_25 = self.averages['EMA25']
        self.ema_30 = self.averages['EMA30']
        self.ema_200 = self.averages['EMA200']
        
        # 12h Trend-Indikator (12 Stunden = 720 Minuten-Bars)
        self.roc_12h = self.roc(self.ticker0.Symbol, 720, Resolution.MINUTE)
        
        # Oszillatoren
        self.rsi_14 = self.rsi(self.ticker0.Symbol, 14, MovingAverageType.Simple, Resolution.MINUTE)
        self.stoch_rsi = self.strsi(self.ticker0.Symbol, 14, 14, 3, 3, Resolution.MINUTE)

        # Variables for tracking the EMA 30 loss condition
        self.loss_ema30 = False
        self.candle_count_since_loss = 0
        self.candle_limit = 6

    def on_data(self, data: Slice):
        # Warten, bis alle Indikatoren geladen sind
        if self.is_warming_up or not self.roc_12h.IsReady or not self.stoch_rsi.IsReady:
            return

        if not data.ContainsKey(self.ticker0.Symbol) or data[self.ticker0.Symbol] is None:
            return

        bar = data[self.ticker0.Symbol]
        current_price = bar.Close
        
        # Indikator-Werte abgreifen
        trend_val = self.roc_12h.Current.Value
        rsi_val = self.rsi_14.Current.Value
        
        # StochRSI Wert extrahieren (StochK)
        stoch_k = self.stoch_rsi.StochK.Current.Value if hasattr(self.stoch_rsi, 'StochK') else self.stoch_rsi.Current.Value

        # Retest Logik: Prüfen, ob einer der EMAs in der aktuellen Kerze berührt wurde
        emas = [self.ema_13.Current.Value, self.ema_25.Current.Value, self.ema_30.Current.Value]
        touched_ema = any(bar.Low <= ema <= bar.High for ema in emas)

        # Konditionen
        uptrend = trend_val > 0
        downtrend = trend_val < 0
        
        rsi_near_50 = 45 <= rsi_val <= 55
        stoch_low = stoch_k < 20
        stoch_high = stoch_k > 80

        current_position = self.portfolio[self.ticker0.Symbol]

        # --- ENTRY CONDITIONS ---
        if not current_position.Invested:
            # LONG
            if uptrend and touched_ema and rsi_near_50 and stoch_low:
                self.set_holdings(self.ticker0.Symbol, 1.0)
                self.Debug(f"LONG Entry at {current_price} | RSI: {rsi_val:.1f} | StochRSI: {stoch_k:.1f}")

            # SHORT
            elif downtrend and touched_ema and rsi_near_50 and stoch_high:
                self.set_holdings(self.ticker0.Symbol, -1.0)
                self.Debug(f"SHORT Entry at {current_price} | RSI: {rsi_val:.1f} | StochRSI: {stoch_k:.1f}")

        # --- EXIT CONDITIONS ---
        else:
            # Exits für Long-Positionen
            if current_position.IsLong:
                if current_price < self.ema_200.Current.Value:
                    self.Liquidate(self.ticker0.Symbol)
                    self.loss_ema30 = False 
                    self.Debug("Hard Exit: Price fell below EMA 200")
                else:
                    if current_price < self.ema_30.Current.Value:
                        if not self.loss_ema30:
                            self.loss_ema30 = True
                            self.candle_count_since_loss = 0
                    else:
                        if self.loss_ema30:
                            self.loss_ema30 = False
                            self.candle_count_since_loss = 0

                    if self.loss_ema30:
                        self.candle_count_since_loss += 1
                        if self.candle_count_since_loss >= self.candle_limit:
                            self.Liquidate(self.ticker0.Symbol)
                            self.loss_ema30 = False
                            self.Debug("Exit: Did not reclaim EMA 30 in time.")

            # Exits für Short-Positionen (invertierte Logik)
            elif current_position.IsShort:
                if current_price > self.ema_200.Current.Value:
                    self.Liquidate(self.ticker0.Symbol)
                    self.loss_ema30 = False
                    self.Debug("Hard Exit: Price rose above EMA 200")
                else:
                    if current_price > self.ema_30.Current.Value:
                        if not self.loss_ema30:
                            self.loss_ema30 = True
                            self.candle_count_since_loss = 0
                    else:
                        if self.loss_ema30:
                            self.loss_ema30 = False
                            self.candle_count_since_loss = 0

                    if self.loss_ema30:
                        self.candle_count_since_loss += 1
                        if self.candle_count_since_loss >= self.candle_limit:
                            self.Liquidate(self.ticker0.Symbol)
                            self.loss_ema30 = False
                            self.Debug("Exit: Did not drop below EMA 30 in time.")

        # Plot EMAs and price
        for avg_name, avg in self.averages.items():
            self.Plot("Dreger", avg_name, avg.Current.Value)

        self.Plot("Dreger", "SPY_Close", current_price)