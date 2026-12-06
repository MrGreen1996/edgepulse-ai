//+------------------------------------------------------------------+
//|                                          EdgePulse_Bridge.mq4    |
//|                       Copyright 2026, EdgePulse AI Platform      |
//|     MT4 Real-Time Telemetry, Tick MFE/MAE, Screenshots & Lock    |
//+------------------------------------------------------------------+
#property copyright "EdgePulse AI"
#property version   "1.10"
#property strict

#include <EdgePulse_Common.mqh>

input string          ServerURL              = "https://journal.samogroup.company/api/v1";
input string          EA_API_Token           = "";
input ENUM_TIMEFRAMES HTF_Analysis_Timeframe = PERIOD_H1;
input ENUM_TIMEFRAMES Trade_Screenshot_Timeframe = PERIOD_CURRENT;
input bool UseCustomHistoryDateRange = false;
input datetime HistoryImportStartDate = D'2026.01.01 00:00';
input datetime HistoryImportEndDate = D'2026.12.31 23:59';
input int HistoryImportDays = 365;
input bool            EnableAutoScreenshots  = true;
input string          ScreenshotTemplateName = "";
input int             MaxHistoryScreenshots  = 25;
input bool            EnableHardLock         = true;
input bool            ShowOnChartHUD         = true;
input int             HUD_Scale_Pct          = 100;

EP_TrackedTrade   g_openTrades[];
EP_TrackedPending g_pendings[];
EP_HudState       g_hud;
datetime          g_lastHeartbeatAt = 0;
datetime          g_lastScanAt      = 0;
long              g_knownClosedTickets[];

bool IsMarketOrderType(int type) { return (type == OP_BUY || type == OP_SELL); }
string DirectionFromType(int type) { return (type == OP_BUY || type == OP_BUYLIMIT || type == OP_BUYSTOP) ? "BUY" : "SELL"; }
string OrderTypeString(int type)
{
   switch(type)
   {
      case OP_BUY:       return "MARKET";
      case OP_SELL:      return "MARKET";
      case OP_BUYLIMIT:  return "BUY_LIMIT";
      case OP_SELLLIMIT: return "SELL_LIMIT";
      case OP_BUYSTOP:   return "BUY_STOP";
      case OP_SELLSTOP:  return "SELL_STOP";
      default:           return "MARKET";
   }
}

bool IsTicketKnownClosed(long ticket)
{
   for(int i = 0; i < ArraySize(g_knownClosedTickets); i++)
      if(g_knownClosedTickets[i] == ticket) return true;
   return false;
}

void MarkTicketKnownClosed(long ticket)
{
   if(IsTicketKnownClosed(ticket)) return;
   int n = ArraySize(g_knownClosedTickets);
   ArrayResize(g_knownClosedTickets, n + 1);
   g_knownClosedTickets[n] = ticket;
}

bool SelectHistoryByTicketSafe(long ticket)
{
   for(int h = OrdersHistoryTotal() - 1; h >= 0; h--)
   {
      if(OrderSelect(h, SELECT_BY_POS, MODE_HISTORY) && (long)OrderTicket() == ticket)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
//| Hard Lock Watchdog: closes all positions & deletes pendings      |
//+------------------------------------------------------------------+
void EnforceHardLockWatchdog()
{
   if(!EnableHardLock || !g_hud.hardLocked) return;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      int t = OrderType();
      int orderTk = OrderTicket();
      if(t == OP_BUY)
      {
         double bid = MarketInfo(OrderSymbol(), MODE_BID);
         if(!OrderClose(orderTk, OrderLots(), bid, 30, clrRed))
            Print("EdgePulse HardLock BUY close failed ticket=", orderTk, " err=", GetLastError());
      }
      else if(t == OP_SELL)
      {
         double ask = MarketInfo(OrderSymbol(), MODE_ASK);
         if(!OrderClose(orderTk, OrderLots(), ask, 30, clrRed))
            Print("EdgePulse HardLock SELL close failed ticket=", orderTk, " err=", GetLastError());
      }
      else
      {
         if(!OrderDelete(orderTk, clrRed))
            Print("EdgePulse HardLock pending delete failed ticket=", orderTk, " err=", GetLastError());
      }
   }
}

//+------------------------------------------------------------------+
//| Update tick-level MFE/MAE for open trades & closest pending      |
//+------------------------------------------------------------------+
void UpdateTickExcursions()
{
   bool changed = false;
   for(int i = 0; i < ArraySize(g_openTrades); i++)
   {
      string sym = g_openTrades[i].symbol;
      double bid = MarketInfo(sym, MODE_BID);
      double ask = MarketInfo(sym, MODE_ASK);
      if(bid <= 0 || ask <= 0) continue;

      if(g_openTrades[i].direction == "BUY")
      {
         if(bid > g_openTrades[i].highWaterMark || g_openTrades[i].highWaterMark == 0)
         {
            g_openTrades[i].highWaterMark = bid;
            double fav = MathMax(0.0, bid - g_openTrades[i].entryPrice);
            if(fav > g_openTrades[i].maxFavDist) { g_openTrades[i].maxFavDist = fav; changed = true; }
         }
         if(bid < g_openTrades[i].lowWaterMark || g_openTrades[i].lowWaterMark == 0)
         {
            g_openTrades[i].lowWaterMark = bid;
            double adv = MathMax(0.0, g_openTrades[i].entryPrice - bid);
            if(adv > g_openTrades[i].maxAdvDist) { g_openTrades[i].maxAdvDist = adv; changed = true; }
         }
      }
      else
      {
         if(ask < g_openTrades[i].lowWaterMark || g_openTrades[i].lowWaterMark == 0)
         {
            g_openTrades[i].lowWaterMark = ask;
            double fav = MathMax(0.0, g_openTrades[i].entryPrice - ask);
            if(fav > g_openTrades[i].maxFavDist) { g_openTrades[i].maxFavDist = fav; changed = true; }
         }
         if(ask > g_openTrades[i].highWaterMark || g_openTrades[i].highWaterMark == 0)
         {
            g_openTrades[i].highWaterMark = ask;
            double adv = MathMax(0.0, ask - g_openTrades[i].entryPrice);
            if(adv > g_openTrades[i].maxAdvDist) { g_openTrades[i].maxAdvDist = adv; changed = true; }
         }
      }
   }

   for(int p = 0; p < ArraySize(g_pendings); p++)
   {
      string sym = g_pendings[p].symbol;
      double curPrice = (g_pendings[p].direction == "BUY") ? MarketInfo(sym, MODE_ASK) : MarketInfo(sym, MODE_BID);
      double spread = MarketInfo(sym, MODE_SPREAD);
      if(curPrice <= 0) continue;
      double dist = MathAbs(curPrice - g_pendings[p].entryPrice);
      double bestDist = MathAbs(g_pendings[p].closestPrice - g_pendings[p].entryPrice);
      if(g_pendings[p].closestPrice <= 0 || dist < bestDist)
      {
         g_pendings[p].closestPrice = curPrice;
         g_pendings[p].closestSpread = spread;
      }
   }

   if(changed)
      EP_SaveTicketExcursions((long)AccountNumber(), g_openTrades);
}

//+------------------------------------------------------------------+
//| Scan MT4 orders for opens, modifications, pendings, and closes   |
//+------------------------------------------------------------------+
void SyncOrderLifecycle()
{
   for(int i = 0; i < ArraySize(g_openTrades); i++) g_openTrades[i].seenThisCycle = false;
   for(int i = 0; i < ArraySize(g_pendings); i++)   g_pendings[i].seenThisCycle   = false;

   for(int pos = 0; pos < OrdersTotal(); pos++)
   {
      if(!OrderSelect(pos, SELECT_BY_POS, MODE_TRADES)) continue;
      int type = OrderType();
      long ticket = (long)OrderTicket();
      string sym = OrderSymbol();
      int digits = (int)MarketInfo(sym, MODE_DIGITS);
      if(digits <= 0) digits = 5;

      if(IsMarketOrderType(type))
      {
         int found = -1;
         for(int j = 0; j < ArraySize(g_openTrades); j++)
            if(g_openTrades[j].ticket == ticket) { found = j; break; }

         if(found < 0)
         {
            int idx = ArraySize(g_openTrades);
            ArrayResize(g_openTrades, idx + 1);
            g_openTrades[idx].ticket        = ticket;
            g_openTrades[idx].symbol        = sym;
            g_openTrades[idx].direction     = DirectionFromType(type);
            g_openTrades[idx].orderType     = OrderTypeString(type);
            g_openTrades[idx].volume        = OrderLots();
            g_openTrades[idx].entryPrice    = OrderOpenPrice();
            g_openTrades[idx].sl            = OrderStopLoss();
            g_openTrades[idx].tp            = OrderTakeProfit();
            g_openTrades[idx].highWaterMark = OrderOpenPrice();
            g_openTrades[idx].lowWaterMark  = OrderOpenPrice();
            g_openTrades[idx].maxFavDist    = 0.0;
            g_openTrades[idx].maxAdvDist    = 0.0;
            g_openTrades[idx].openTime      = OrderOpenTime();
            g_openTrades[idx].seenThisCycle = true;

            ENUM_TIMEFRAMES resolvedTradeTf = EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe);
            double atr = iATR(sym, resolvedTradeTf, 14, 1);
            double spread = MarketInfo(sym, MODE_SPREAD);
            string preBars = EP_BuildCandlesJson(sym, resolvedTradeTf, 100);
            string payload = StringFormat(
               "{\"broker_ticket\":%I64d,\"symbol\":\"%s\",\"direction\":\"%s\",\"order_type\":\"%s\","
               "\"entry_tf\":\"%s\",\"analysis_tf\":\"%s\",\"open_time\":\"%s\",\"volume_lots\":%.4f,"
               "\"actual_entry_price\":%s,\"initial_sl\":%s,\"initial_tp\":%s,"
               "\"spread_at_entry\":%.2f,\"atr_entry\":%s,\"pre_entry_candles\":%s}",
               ticket, EP_JsonEscape(sym), g_openTrades[idx].direction, g_openTrades[idx].orderType,
               EP_TimeframeToString(resolvedTradeTf), EP_TimeframeToString(HTF_Analysis_Timeframe),
               EP_TimeToIso8601(EP_BrokerTimeToUtc(OrderOpenTime())), OrderLots(),
               DoubleToString(OrderOpenPrice(), digits),
               DoubleToString(OrderStopLoss(), digits),
               DoubleToString(OrderTakeProfit(), digits),
               spread, DoubleToString(atr, digits), preBars
            );
            string resp = "";
            EP_SendJsonRequest(ServerURL, "/ea/events/trade-opened", EA_API_Token, payload, resp, true);
            if(EnableAutoScreenshots)
               EP_CaptureAndUploadScreenshots(
                  ServerURL, EA_API_Token, ticket, sym, resolvedTradeTf, HTF_Analysis_Timeframe,
                  "EA_OPEN", g_openTrades[idx].direction, g_openTrades[idx].openTime, 0,
                  OrderOpenPrice(), 0.0, OrderStopLoss(), OrderTakeProfit(), OrderLots(),
                  0.0, 0.0, 0.0, ScreenshotTemplateName
               );
            EP_SaveTicketExcursions((long)AccountNumber(), g_openTrades);
         }
         else
         {
            g_openTrades[found].seenThisCycle = true;
            double newSl = OrderStopLoss();
            double newTp = OrderTakeProfit();
            double newVol = OrderLots();
            if(MathAbs(newSl - g_openTrades[found].sl) > Point ||
               MathAbs(newTp - g_openTrades[found].tp) > Point ||
               MathAbs(newVol - g_openTrades[found].volume) > 0.0001)
            {
               double closedVol = (newVol < g_openTrades[found].volume) ? (g_openTrades[found].volume - newVol) : 0.0;
               double curPrice = (g_openTrades[found].direction == "BUY") ? MarketInfo(sym, MODE_BID) : MarketInfo(sym, MODE_ASK);
               string modPayload = StringFormat(
                  "{\"broker_ticket\":%I64d,\"event_time\":\"%s\",\"old_sl\":%s,\"new_sl\":%s,"
                  "\"old_tp\":%s,\"new_tp\":%s,\"closed_volume\":%.4f,\"price_at_event\":%s}",
                  ticket, EP_TimeToIso8601(TimeGMT()),
                  DoubleToString(g_openTrades[found].sl, digits),
                  DoubleToString(newSl, digits),
                  DoubleToString(g_openTrades[found].tp, digits),
                  DoubleToString(newTp, digits),
                  closedVol,
                  DoubleToString(curPrice, digits)
               );
               string resp = "";
               EP_SendJsonRequest(ServerURL, "/ea/events/trade-modified", EA_API_Token, modPayload, resp, true);
               g_openTrades[found].sl = newSl;
               g_openTrades[found].tp = newTp;
               g_openTrades[found].volume = newVol;
               EP_SaveTicketExcursions((long)AccountNumber(), g_openTrades);
            }
         }
      }
      else
      {
         int pFound = -1;
         for(int k = 0; k < ArraySize(g_pendings); k++)
            if(g_pendings[k].ticket == ticket) { pFound = k; break; }

         if(pFound < 0)
         {
            int idx = ArraySize(g_pendings);
            ArrayResize(g_pendings, idx + 1);
            g_pendings[idx].ticket        = ticket;
            g_pendings[idx].symbol        = sym;
            g_pendings[idx].direction     = DirectionFromType(type);
            g_pendings[idx].orderType     = OrderTypeString(type);
            g_pendings[idx].volume        = OrderLots();
            g_pendings[idx].entryPrice    = OrderOpenPrice();
            g_pendings[idx].sl            = OrderStopLoss();
            g_pendings[idx].tp            = OrderTakeProfit();
            g_pendings[idx].closestPrice  = (g_pendings[idx].direction == "BUY") ? MarketInfo(sym, MODE_ASK) : MarketInfo(sym, MODE_BID);
            g_pendings[idx].closestSpread = MarketInfo(sym, MODE_SPREAD);
            g_pendings[idx].atrAtPlace    = iATR(sym, EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe), 14, 1);
            g_pendings[idx].placeTime     = OrderOpenTime();
            g_pendings[idx].seenThisCycle = true;

            string pPayload = StringFormat(
               "{\"broker_ticket\":%I64d,\"event_action\":\"PENDING_PLACED\",\"symbol\":\"%s\","
               "\"direction\":\"%s\",\"order_type\":\"%s\",\"entry_price\":%s,\"sl\":%s,\"tp\":%s,"
               "\"volume_lots\":%.4f,\"spread_at_event\":%.2f,\"atr_entry\":%s,\"entry_tf\":\"%s\",\"event_time\":\"%s\"}",
               ticket, EP_JsonEscape(sym), g_pendings[idx].direction, g_pendings[idx].orderType,
               DoubleToString(OrderOpenPrice(), digits),
               DoubleToString(OrderStopLoss(), digits),
               DoubleToString(OrderTakeProfit(), digits),
               OrderLots(), g_pendings[idx].closestSpread,
               DoubleToString(g_pendings[idx].atrAtPlace, digits),
               EP_TimeframeToString(EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe)),
               EP_TimeToIso8601(TimeGMT())
            );
            string resp = "";
            EP_SendJsonRequest(ServerURL, "/ea/events/pending", EA_API_Token, pPayload, resp, true);
         }
         else
         {
            g_pendings[pFound].seenThisCycle = true;
            if(MathAbs(OrderOpenPrice() - g_pendings[pFound].entryPrice) > Point ||
               MathAbs(OrderStopLoss() - g_pendings[pFound].sl) > Point ||
               MathAbs(OrderTakeProfit() - g_pendings[pFound].tp) > Point)
            {
               g_pendings[pFound].entryPrice = OrderOpenPrice();
               g_pendings[pFound].sl = OrderStopLoss();
               g_pendings[pFound].tp = OrderTakeProfit();
               string mPayload = StringFormat(
                  "{\"broker_ticket\":%I64d,\"event_action\":\"PENDING_MODIFIED\",\"symbol\":\"%s\","
                  "\"direction\":\"%s\",\"order_type\":\"%s\",\"entry_price\":%s,\"sl\":%s,\"tp\":%s,"
                  "\"volume_lots\":%.4f,\"event_time\":\"%s\"}",
                  ticket, EP_JsonEscape(sym), g_pendings[pFound].direction, g_pendings[pFound].orderType,
                  DoubleToString(OrderOpenPrice(), digits), DoubleToString(OrderStopLoss(), digits),
                  DoubleToString(OrderTakeProfit(), digits), OrderLots(), EP_TimeToIso8601(TimeGMT())
               );
               string resp = "";
               EP_SendJsonRequest(ServerURL, "/ea/events/pending", EA_API_Token, mPayload, resp, true);
            }
         }
      }
   }

   for(int i = ArraySize(g_openTrades) - 1; i >= 0; i--)
   {
      if(g_openTrades[i].seenThisCycle) continue;
      long ticket = g_openTrades[i].ticket;
      if(SelectHistoryByTicketSafe(ticket) && OrderCloseTime() > 0)
      {
         string sym = OrderSymbol();
         int digits = (int)MarketInfo(sym, MODE_DIGITS);
         if(digits <= 0) digits = 5;
         double pipSize = EP_GetPipSize(sym);
         double mfePips = g_openTrades[i].maxFavDist / pipSize;
         double maePips = g_openTrades[i].maxAdvDist / pipSize;
         double grossPnl = OrderProfit();
         double netPnl = OrderProfit() + OrderCommission() + OrderSwap();
         ENUM_TIMEFRAMES resolvedTradeTf = EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe);
         double atrExit = iATR(sym, resolvedTradeTf, 14, 1);
         string inBars = EP_BuildCandlesJson(sym, resolvedTradeTf, 100, g_openTrades[i].openTime);

         string cPayload = StringFormat(
            "{\"broker_ticket\":%I64d,\"close_time\":\"%s\",\"exit_price\":%s,"
            "\"gross_pnl\":%.2f,\"net_pnl\":%.2f,\"commission\":%.2f,\"swap\":%.2f,"
            "\"mfe_pips\":%.2f,\"mae_pips\":%.2f,\"mfe_price_distance\":%s,\"mae_price_distance\":%s,"
            "\"atr_exit\":%s,\"final_sl\":%s,\"final_tp\":%s,\"in_trade_candles\":%s}",
            ticket, EP_TimeToIso8601(EP_BrokerTimeToUtc(OrderCloseTime())), DoubleToString(OrderClosePrice(), digits),
            grossPnl, netPnl, OrderCommission(), OrderSwap(),
            mfePips, maePips,
            DoubleToString(g_openTrades[i].maxFavDist, digits),
            DoubleToString(g_openTrades[i].maxAdvDist, digits),
            DoubleToString(atrExit, digits),
            DoubleToString(OrderStopLoss(), digits),
            DoubleToString(OrderTakeProfit(), digits),
            inBars
         );
         string resp = "";
         EP_SendJsonRequest(ServerURL, "/ea/events/trade-closed", EA_API_Token, cPayload, resp, true);
         if(EnableAutoScreenshots)
         {
            double balBase = MathMax(1.0, AccountBalance() - netPnl);
            double pnlPct = (netPnl / balBase) * 100.0;
            double riskDist = (g_openTrades[i].sl > 0.0) ? MathAbs(g_openTrades[i].entryPrice - g_openTrades[i].sl) : 0.0;
            double rrReal = (riskDist > 0.0)
               ? (((g_openTrades[i].direction == "BUY") ? (OrderClosePrice() - g_openTrades[i].entryPrice) : (g_openTrades[i].entryPrice - OrderClosePrice())) / riskDist)
               : 0.0;
            EP_CaptureAndUploadScreenshots(
               ServerURL, EA_API_Token, ticket, sym, resolvedTradeTf, HTF_Analysis_Timeframe,
               "EA_CLOSE", g_openTrades[i].direction, g_openTrades[i].openTime, OrderCloseTime(),
               g_openTrades[i].entryPrice, OrderClosePrice(), OrderStopLoss(), OrderTakeProfit(),
               OrderLots(), netPnl, pnlPct, rrReal, ScreenshotTemplateName
            );
         }
         MarkTicketKnownClosed(ticket);
      }

      int last = ArraySize(g_openTrades) - 1;
      if(i != last) g_openTrades[i] = g_openTrades[last];
      ArrayResize(g_openTrades, last);
      EP_SaveTicketExcursions((long)AccountNumber(), g_openTrades);
   }

   for(int p = ArraySize(g_pendings) - 1; p >= 0; p--)
   {
      if(g_pendings[p].seenThisCycle) continue;
      long ticket = g_pendings[p].ticket;
      bool becameOpen = false;
      for(int j = 0; j < ArraySize(g_openTrades); j++)
         if(g_openTrades[j].ticket == ticket) { becameOpen = true; break; }

      if(!becameOpen && SelectHistoryByTicketSafe(ticket))
      {
         int digits = (int)MarketInfo(g_pendings[p].symbol, MODE_DIGITS);
         if(digits <= 0) digits = 5;
         string cPayload = StringFormat(
            "{\"broker_ticket\":%I64d,\"event_action\":\"PENDING_CANCELLED\",\"symbol\":\"%s\","
            "\"direction\":\"%s\",\"order_type\":\"%s\",\"entry_price\":%s,\"sl\":%s,\"tp\":%s,"
            "\"volume_lots\":%.4f,\"closest_market_price\":%s,\"spread_at_event\":%.2f,\"atr_entry\":%s,\"event_time\":\"%s\"}",
            ticket, EP_JsonEscape(g_pendings[p].symbol), g_pendings[p].direction, g_pendings[p].orderType,
            DoubleToString(g_pendings[p].entryPrice, digits),
            DoubleToString(g_pendings[p].sl, digits),
            DoubleToString(g_pendings[p].tp, digits),
            g_pendings[p].volume,
            DoubleToString(g_pendings[p].closestPrice, digits),
            g_pendings[p].closestSpread,
            DoubleToString(g_pendings[p].atrAtPlace, digits),
            EP_TimeToIso8601(TimeGMT())
         );
         string resp = "";
         EP_SendJsonRequest(ServerURL, "/ea/events/pending", EA_API_Token, cPayload, resp, true);
      }

      int last = ArraySize(g_pendings) - 1;
      if(p != last) g_pendings[p] = g_pendings[last];
      ArrayResize(g_pendings, last);
   }
}

//+------------------------------------------------------------------+
//| Process server commands using balanced brace-depth parser        |
//+------------------------------------------------------------------+
void ProcessServerCommands(string hbResponse)
{
   string chunks[];
   int count = EP_ExtractCommandChunks(hbResponse, chunks);
   for(int i = 0; i < count; i++)
   {
      string cmdId = EP_JsonGetString(chunks[i], "id", "");
      string cmdType = EP_JsonGetString(chunks[i], "command_type", "");

      if(cmdType == "HARD_LOCK_CLOSE_ALL" || cmdType == "ENABLE_LOCK")
      {
         g_hud.hardLocked = true;
         EnforceHardLockWatchdog();
      }
      else if(cmdType == "DISABLE_LOCK")
      {
         g_hud.hardLocked = false;
      }
      else if(cmdType == "IMPORT_ENRICHED_HISTORY")
      {
         int lookbackDays = EP_JsonGetInt(chunks[i], "lookback_days", 365);
         ImportEnrichedHistoryBatches(lookbackDays);
      }
      else if(cmdType == "FETCH_POST_EXIT_BARS")
      {
         long   ticket     = EP_JsonGetLong(chunks[i], "broker_ticket", 0);
         string sym        = EP_JsonGetString(chunks[i], "symbol", Symbol());
         string tfStr      = EP_JsonGetString(chunks[i], "timeframe", "M15");
         string windowType = EP_JsonGetString(chunks[i], "window_type", "FIXED_30M");
         int    barsCount  = MathMax(5, MathMin(60, EP_JsonGetInt(chunks[i], "bars_count", 25)));
         ENUM_TIMEFRAMES tf = EP_StringToTimeframe(tfStr);
         string postBars   = EP_BuildCandlesJson(sym, tf, barsCount);
         string cmdIdJson  = (cmdId != "") ? ("\"" + EP_JsonEscape(cmdId) + "\"") : "null";
         string postBody   = StringFormat(
            "{\"broker_ticket\":%I64d,\"window_type\":\"%s\",\"command_id\":%s,\"bars\":%s}",
            ticket, EP_JsonEscape(windowType), cmdIdJson, postBars
         );
         string postResp = "";
         EP_SendJsonRequest(ServerURL, "/ea/events/post-exit-bars", EA_API_Token, postBody, postResp, true);
         if(EnableAutoScreenshots && ticket > 0)
         {
            ENUM_TIMEFRAMES shotTf = (Trade_Screenshot_Timeframe != PERIOD_CURRENT) ? Trade_Screenshot_Timeframe : tf;
            EP_CaptureAndUploadScreenshots(
               ServerURL, EA_API_Token, ticket, sym, shotTf, HTF_Analysis_Timeframe,
               "EA_POST_EXIT", "BUY", 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, ScreenshotTemplateName
            );
         }
      }
      else if(cmdType == "CAPTURE_TRADE_SCREENSHOT")
      {
         long   ticket   = EP_JsonGetLong(chunks[i], "broker_ticket", 0);
         string sym      = EP_JsonGetString(chunks[i], "symbol", Symbol());
         string dir      = EP_JsonGetString(chunks[i], "direction", "BUY");
         string tfStr    = EP_JsonGetString(chunks[i], "entry_tf", "M15");
         long   openUnix = EP_JsonGetLong(chunks[i], "open_time_unix", 0);
         long   closeUnix = EP_JsonGetLong(chunks[i], "close_time_unix", 0);
         double entryPx  = EP_JsonGetDouble(chunks[i], "entry_price", 0.0);
         double exitPx   = EP_JsonGetDouble(chunks[i], "exit_price", 0.0);
         double sl       = EP_JsonGetDouble(chunks[i], "sl", 0.0);
         double tp       = EP_JsonGetDouble(chunks[i], "tp", 0.0);
         double vol      = EP_JsonGetDouble(chunks[i], "volume", 0.01);
         double netPnl   = EP_JsonGetDouble(chunks[i], "net_pnl", 0.0);
         double pnlPct   = EP_JsonGetDouble(chunks[i], "pnl_pct", 0.0);
         double rr       = EP_JsonGetDouble(chunks[i], "rr_realized", 0.0);
         ENUM_TIMEFRAMES tf = EP_StringToTimeframe(tfStr);
         ENUM_TIMEFRAMES shotTf = (Trade_Screenshot_Timeframe != PERIOD_CURRENT) ? Trade_Screenshot_Timeframe : tf;
         datetime openBr  = (openUnix > 0) ? EP_UtcToBrokerTime((datetime)openUnix) : 0;
         datetime closeBr = (closeUnix > 0) ? EP_UtcToBrokerTime((datetime)closeUnix) : 0;
         if(ticket > 0)
         {
            EP_CaptureAnnotatedShot(
               ServerURL, EA_API_Token, ticket, sym, shotTf,
               (closeBr > 0 ? "EA_CLOSE_ENTRY_TF" : "EA_OPEN_ENTRY_TF"),
               (closeBr > 0 ? "CLOSE" : "OPEN"),
               dir, openBr, closeBr, entryPx, exitPx, sl, tp, vol, netPnl, pnlPct, rr, ScreenshotTemplateName
            );
         }
      }

      if(cmdId != "")
      {
         string ackResp = "";
         EP_SendJsonRequest(ServerURL, "/ea/commands/" + cmdId + "/ack", EA_API_Token,
                            "{\"status\":\"ACKED\"}", ackResp, false);
      }
   }
}

//+------------------------------------------------------------------+
//| Send 5-second Heartbeat                                          |
//+------------------------------------------------------------------+
void SendHeartbeat()
{
   string openTicketsJson = "[";
   for(int i = 0; i < ArraySize(g_openTrades); i++)
   {
      if(i > 0) openTicketsJson += ",";
      openTicketsJson += IntegerToString(g_openTrades[i].ticket);
   }
   openTicketsJson += "]";

   string body = StringFormat(
      "{\"broker_name\":\"%s\",\"server_name\":\"%s\",\"account_number\":\"%d\","
      "\"platform\":\"MT4\",\"currency\":\"%s\",\"balance\":%.2f,\"equity\":%.2f,"
      "\"margin\":%.2f,\"floating_pnl\":%.2f,\"open_tickets\":%s,\"chart_symbol\":\"%s\",\"chart_spread\":%.2f}",
      EP_JsonEscape(AccountCompany()), EP_JsonEscape(AccountServer()), AccountNumber(),
      EP_JsonEscape(AccountCurrency()), AccountBalance(), AccountEquity(),
      AccountMargin(), AccountProfit(), openTicketsJson,
      EP_JsonEscape(Symbol()), MarketInfo(Symbol(), MODE_SPREAD)
   );

   string resp = "";
   if(EP_SendJsonRequest(ServerURL, "/ea/heartbeat", EA_API_Token, body, resp, false))
   {
      g_hud.connected   = true;
      g_hud.dailyHpPct  = EP_JsonGetDouble(resp, "daily_hp_remaining_pct", g_hud.dailyHpPct);
      g_hud.tiltScore   = EP_JsonGetInt(resp, "tilt_meter_score", g_hud.tiltScore);
      g_hud.hardLocked  = EP_JsonGetBool(resp, "is_hard_locked", false);
      g_hud.statusText  = "Synced";
      ProcessServerCommands(resp);
   }
   else
   {
      g_hud.connected  = false;
      g_hud.statusText = "Reconnecting";
   }
}

//+------------------------------------------------------------------+
//| Upload enriched closed broker history in 15-trade batches        |
//+------------------------------------------------------------------+
void ImportEnrichedHistoryBatches(int lookbackDays = 365)
{
   int fallbackDays = UseCustomHistoryDateRange ? lookbackDays : HistoryImportDays;
   datetime rangeStart, rangeEnd;
   if(!EP_ResolveHistoryDateRange(UseCustomHistoryDateRange, HistoryImportStartDate, HistoryImportEndDate,
                                fallbackDays, rangeStart, rangeEnd))
   {
      g_hud.statusText = "Invalid history date range";
      EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
      return;
   }
   int total = OrdersHistoryTotal();
   int sentTotal = 0;
   int sentBatches = 0;
   int candidateCount = 0;

   for(int i = 0; i < total; i++)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY)) continue;
      int orderType = OrderType();
      if(orderType != OP_BUY && orderType != OP_SELL) continue;
      if(OrderCloseTime() < rangeStart || OrderCloseTime() > rangeEnd) continue;
      candidateCount++;
   }

   string batchItems = "";
   int batchCount = 0;
   int seenCount = 0;
   double histBalBase = MathMax(1.0, AccountBalance());

   for(int i = 0; i < total; i++)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY)) continue;
      int orderType = OrderType();
      if(orderType != OP_BUY && orderType != OP_SELL) continue;
      if(OrderCloseTime() < rangeStart || OrderCloseTime() > rangeEnd) continue;
      seenCount++;

      long   hTicket    = (long)OrderTicket();
      string hSym       = OrderSymbol();
      string hDir       = (orderType == OP_BUY ? "BUY" : "SELL");
      datetime hOpenTm  = OrderOpenTime();
      datetime hCloseTm = OrderCloseTime();
      double hVol       = OrderLots();
      double hEntryPx   = OrderOpenPrice();
      double hExitPx    = OrderClosePrice();
      double hSl        = OrderStopLoss();
      double hTp        = OrderTakeProfit();
      double hComm      = OrderCommission();
      double hSwap      = OrderSwap();
      double hGross     = OrderProfit();
      double hNet       = hGross + hComm + hSwap;

      string item = EP_BuildEnrichedHistoryItemJson(
         hTicket, hSym, hDir, hOpenTm, hCloseTm,
         hVol, hEntryPx, hExitPx, hSl, hTp, hComm, hSwap, hGross
      );

      if(batchCount > 0) batchItems += ",";
      batchItems += item;
      batchCount++;

      if(batchCount == 15 || seenCount == candidateCount)
      {
         string payload = "{\"trades\":[" + batchItems + "]}";
         string resp = "";
         if(EP_SendJsonRequest(ServerURL, "/ea/history-import", EA_API_Token, payload, resp, true))
         {
            sentTotal += batchCount;
            sentBatches++;
         }
         batchItems = "";
         batchCount = 0;
      }

      if(EnableAutoScreenshots && MaxHistoryScreenshots > 0 && seenCount > MathMax(0, candidateCount - MaxHistoryScreenshots))
      {
         ENUM_TIMEFRAMES shotTf = EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe);
         double hRisk = (hSl > 0.0) ? MathAbs(hEntryPx - hSl) : 0.0;
         double hRr = (hRisk > 0.0)
            ? (((hDir == "BUY") ? (hExitPx - hEntryPx) : (hEntryPx - hExitPx)) / hRisk)
            : 0.0;
         double hPct = (hNet / histBalBase) * 100.0;
         EP_CaptureAndUploadScreenshots(
            ServerURL, EA_API_Token, hTicket, hSym, shotTf, HTF_Analysis_Timeframe,
            "EA_OPEN", hDir, hOpenTm, hCloseTm, hEntryPx, hExitPx, hSl, hTp, hVol,
            hNet, hPct, hRr, ScreenshotTemplateName
         );
         EP_CaptureAnnotatedShot(
            ServerURL, EA_API_Token, hTicket, hSym, shotTf,
            "EA_CLOSE_ENTRY_TF", "CLOSE", hDir, hOpenTm, hCloseTm,
            hEntryPx, hExitPx, hSl, hTp, hVol, hNet, hPct, hRr, ScreenshotTemplateName
         );
      }
   }
   Print("Imported ", sentTotal, " trades in range [", TimeToString(rangeStart), " .. ", TimeToString(rangeEnd), "] across ", sentBatches, " batches; pending queue=", EP_CountQueuedItems());
   g_hud.statusText = StringFormat("Imported %d / %d batches", sentTotal, sentBatches);
   EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
}

void ImportClosedHistoryBatches()
{
   ImportEnrichedHistoryBatches(HistoryImportDays);
}

int OnInit()
{
   if(StringLen(EA_API_Token) < 10)
      Print("EdgePulse_Bridge Warning: Please set EA_API_Token in EA inputs.");

   g_hud.minimized   = false;
   g_hud.connected   = false;
   g_hud.dailyHpPct  = 100.0;
   g_hud.tiltScore   = 0;
   g_hud.hardLocked  = false;
   g_hud.statusText  = "Initializing";

   EP_LoadTicketExcursions((long)AccountNumber(), g_openTrades);
   EventSetMillisecondTimer(200);
   SendHeartbeat();
   g_hud.queuedCount = EP_CountQueuedItems();
   EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   EP_SaveTicketExcursions((long)AccountNumber(), g_openTrades);
   EP_DeleteHud();
}

void OnTick()
{
   UpdateTickExcursions();
   EnforceHardLockWatchdog();
}

void OnTimer()
{
   EnforceHardLockWatchdog();
   datetime now = TimeGMT();
   if(now - g_lastScanAt >= 1)
   {
      g_lastScanAt = now;
      SyncOrderLifecycle();
      EP_FlushOfflineQueue(ServerURL, EA_API_Token, 3);
   }
   if(now - g_lastHeartbeatAt >= 5)
   {
      g_lastHeartbeatAt = now;
      SendHeartbeat();
      g_hud.queuedCount = EP_CountQueuedItems();
      EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
   }
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(id == CHARTEVENT_CHART_CHANGE)
   {
      EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
   }
   else if(id == CHARTEVENT_OBJECT_CLICK)
   {
      if(sparam == EP_HUD_PREFIX + "BTN_MIN")
      {
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         g_hud.minimized = !g_hud.minimized;
         EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
      }
      else if(sparam == EP_HUD_PREFIX + "BTN_IMP")
      {
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         ImportClosedHistoryBatches();
      }
   }
}
//+------------------------------------------------------------------+
