//+------------------------------------------------------------------+
//|                                          EdgePulse_Bridge.mq5    |
//|                       Copyright 2026, EdgePulse AI Platform      |
//|     MT5 Real-Time Telemetry, Tick MFE/MAE, Screenshots & Lock    |
//+------------------------------------------------------------------+
#property copyright "EdgePulse AI"
#property version   "1.10"

#include <Trade\Trade.mqh>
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

struct EP_HistoryPosAgg
{
   long     posId;
   long     entryOrderTicket;
   string   symbol;
   string   direction;
   datetime openTime;
   datetime closeTime;
   double   entryPrice;
   double   exitPrice;
   double   volume;
   double   signedVolume;
   double   commission;
   double   swap;
   double   grossPnl;
   double   initialSl;
   double   initialTp;
   bool     hasInDeal;
   bool     hasOutDeal;
};

CTrade            g_trade;
EP_TrackedTrade   g_openTrades[];
EP_TrackedPending g_pendings[];
EP_HudState       g_hud;
datetime          g_lastHeartbeatAt = 0;
datetime          g_lastScanAt      = 0;

string Mql5DirectionFromPosition(ENUM_POSITION_TYPE t) { return (t == POSITION_TYPE_BUY) ? "BUY" : "SELL"; }
string Mql5DirectionFromOrder(ENUM_ORDER_TYPE t)
{
   return (t == ORDER_TYPE_BUY || t == ORDER_TYPE_BUY_LIMIT || t == ORDER_TYPE_BUY_STOP || t == ORDER_TYPE_BUY_STOP_LIMIT) ? "BUY" : "SELL";
}
string Mql5OrderTypeString(ENUM_ORDER_TYPE t)
{
   switch(t)
   {
      case ORDER_TYPE_BUY_LIMIT:  return "BUY_LIMIT";
      case ORDER_TYPE_SELL_LIMIT: return "SELL_LIMIT";
      case ORDER_TYPE_BUY_STOP:   return "BUY_STOP";
      case ORDER_TYPE_SELL_STOP:  return "SELL_STOP";
      default:                    return "MARKET";
   }
}

//+------------------------------------------------------------------+
//| Hard Lock Watchdog: closes positions and removes pending orders  |
//+------------------------------------------------------------------+
void EnforceHardLockWatchdog()
{
   if(!EnableHardLock || !g_hud.hardLocked) return;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong posTk = PositionGetTicket(i);
      if(posTk > 0 && PositionSelectByTicket(posTk))
         g_trade.PositionClose(posTk, 30);
   }
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong orderTk = OrderGetTicket(i);
      if(orderTk > 0 && OrderSelect(orderTk))
         g_trade.OrderDelete(orderTk);
   }
}

//+------------------------------------------------------------------+
//| Update tick-level MFE/MAE & pending near-miss closest price      |
//+------------------------------------------------------------------+
void UpdateTickExcursions()
{
   bool changed = false;
   for(int i = 0; i < ArraySize(g_openTrades); i++)
   {
      string sym = g_openTrades[i].symbol;
      double bid = SymbolInfoDouble(sym, SYMBOL_BID);
      double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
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
      double curPrice = (g_pendings[p].direction == "BUY") ? SymbolInfoDouble(sym, SYMBOL_ASK) : SymbolInfoDouble(sym, SYMBOL_BID);
      double spread = (double)SymbolInfoInteger(sym, SYMBOL_SPREAD);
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
      EP_SaveTicketExcursions(AccountInfoInteger(ACCOUNT_LOGIN), g_openTrades);
}

//+------------------------------------------------------------------+
//| Helper: read single indicator value in MQL5                      |
//+------------------------------------------------------------------+
double GetAtr14(string symbol, ENUM_TIMEFRAMES tf)
{
   int handle = iATR(symbol, tf, 14);
   if(handle == INVALID_HANDLE) return 0.0;
   double buf[];
   ArraySetAsSeries(buf, true);
   double val = 0.0;
   if(CopyBuffer(handle, 0, 1, 1, buf) > 0) val = buf[0];
   IndicatorRelease(handle);
   return val;
}

//+------------------------------------------------------------------+
//| Emit closed trade details from MT5 history deals                 |
//+------------------------------------------------------------------+
void EmitClosedTradeByPosition(long posTicket, const EP_TrackedTrade &tracked)
{
   datetime fromTime = tracked.openTime > 0 ? tracked.openTime - 60 : TimeCurrent() - 86400 * 7;
   if(!HistorySelectByPosition(posTicket))
      HistorySelect(fromTime, TimeCurrent() + 60);

   double exitPrice = 0.0;
   datetime closeBrokerTime = 0;
   double grossPnl = 0.0;
   double commission = 0.0;
   double swap = 0.0;
   int dealsCount = HistoryDealsTotal();
   for(int d = 0; d < dealsCount; d++)
   {
      ulong dealTicket = HistoryDealGetTicket(d);
      if(dealTicket == 0) continue;
      if((long)HistoryDealGetInteger(dealTicket, DEAL_POSITION_ID) != posTicket) continue;
      commission += HistoryDealGetDouble(dealTicket, DEAL_COMMISSION);
      swap       += HistoryDealGetDouble(dealTicket, DEAL_SWAP);
      grossPnl   += HistoryDealGetDouble(dealTicket, DEAL_PROFIT);
      long entryFlag = HistoryDealGetInteger(dealTicket, DEAL_ENTRY);
      if(entryFlag == DEAL_ENTRY_OUT || entryFlag == DEAL_ENTRY_INOUT || entryFlag == DEAL_ENTRY_OUT_BY)
      {
         exitPrice = HistoryDealGetDouble(dealTicket, DEAL_PRICE);
         closeBrokerTime = (datetime)HistoryDealGetInteger(dealTicket, DEAL_TIME);
      }
   }

   datetime closeUtc = (closeBrokerTime > 0) ? EP_BrokerTimeToUtc(closeBrokerTime) : TimeGMT();
   string sym = tracked.symbol;
   int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   if(digits <= 0) digits = 5;
   if(exitPrice <= 0)
      exitPrice = (tracked.direction == "BUY") ? SymbolInfoDouble(sym, SYMBOL_BID) : SymbolInfoDouble(sym, SYMBOL_ASK);

   double pipSize = EP_GetPipSize(sym);
   double mfePips = tracked.maxFavDist / pipSize;
   double maePips = tracked.maxAdvDist / pipSize;
   double netPnl = grossPnl + commission + swap;
   ENUM_TIMEFRAMES resolvedTradeTf = EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe);
   double atrExit = GetAtr14(sym, resolvedTradeTf);
   string inBars = EP_BuildCandlesJson(sym, resolvedTradeTf, 100, tracked.openTime);

   string payload = StringFormat(
      "{\"broker_ticket\":%I64d,\"close_time\":\"%s\",\"exit_price\":%s,"
      "\"gross_pnl\":%.2f,\"net_pnl\":%.2f,\"commission\":%.2f,\"swap\":%.2f,"
      "\"mfe_pips\":%.2f,\"mae_pips\":%.2f,\"mfe_price_distance\":%s,\"mae_price_distance\":%s,"
      "\"atr_exit\":%s,\"final_sl\":%s,\"final_tp\":%s,\"in_trade_candles\":%s}",
      posTicket, EP_TimeToIso8601(closeUtc), DoubleToString(exitPrice, digits),
      grossPnl, netPnl, commission, swap,
      mfePips, maePips,
      DoubleToString(tracked.maxFavDist, digits),
      DoubleToString(tracked.maxAdvDist, digits),
      DoubleToString(atrExit, digits),
      DoubleToString(tracked.sl, digits),
      DoubleToString(tracked.tp, digits),
      inBars
   );
   string resp = "";
   EP_SendJsonRequest(ServerURL, "/ea/events/trade-closed", EA_API_Token, payload, resp, true);
   if(EnableAutoScreenshots)
   {
      double balBase = MathMax(1.0, AccountInfoDouble(ACCOUNT_BALANCE) - netPnl);
      double pnlPct = (netPnl / balBase) * 100.0;
      double riskDist = (tracked.sl > 0.0) ? MathAbs(tracked.entryPrice - tracked.sl) : 0.0;
      double rrReal = (riskDist > 0.0)
         ? (((tracked.direction == "BUY") ? (exitPrice - tracked.entryPrice) : (tracked.entryPrice - exitPrice)) / riskDist)
         : 0.0;
      EP_CaptureAndUploadScreenshots(
         ServerURL, EA_API_Token, posTicket, sym, resolvedTradeTf, HTF_Analysis_Timeframe,
         "EA_CLOSE", tracked.direction, tracked.openTime, closeBrokerTime,
         tracked.entryPrice, exitPrice, tracked.sl, tracked.tp,
         tracked.volume, netPnl, pnlPct, rrReal, ScreenshotTemplateName
      );
   }
}

//+------------------------------------------------------------------+
//| Sync open positions and pending orders in MT5                    |
//+------------------------------------------------------------------+
void SyncOrderLifecycle()
{
   for(int i = 0; i < ArraySize(g_openTrades); i++) g_openTrades[i].seenThisCycle = false;
   for(int i = 0; i < ArraySize(g_pendings); i++)   g_pendings[i].seenThisCycle   = false;

   for(int p = 0; p < PositionsTotal(); p++)
   {
      ulong posTicket = PositionGetTicket(p);
      if(posTicket == 0 || !PositionSelectByTicket(posTicket)) continue;

      long ticket = (long)PositionGetInteger(POSITION_IDENTIFIER);
      string sym = PositionGetString(POSITION_SYMBOL);
      int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      if(digits <= 0) digits = 5;
      ENUM_POSITION_TYPE pType = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      double vol = PositionGetDouble(POSITION_VOLUME);
      double openPrice = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl = PositionGetDouble(POSITION_SL);
      double tp = PositionGetDouble(POSITION_TP);
      datetime openTime = (datetime)PositionGetInteger(POSITION_TIME);

      int found = -1;
      for(int j = 0; j < ArraySize(g_openTrades); j++)
         if(g_openTrades[j].ticket == ticket) { found = j; break; }

      if(found < 0)
      {
         int idx = ArraySize(g_openTrades);
         ArrayResize(g_openTrades, idx + 1);
         g_openTrades[idx].ticket        = ticket;
         g_openTrades[idx].symbol        = sym;
         g_openTrades[idx].direction     = Mql5DirectionFromPosition(pType);
         g_openTrades[idx].orderType     = "MARKET";
         g_openTrades[idx].volume        = vol;
         g_openTrades[idx].entryPrice    = openPrice;
         g_openTrades[idx].sl            = sl;
         g_openTrades[idx].tp            = tp;
         g_openTrades[idx].highWaterMark = openPrice;
         g_openTrades[idx].lowWaterMark  = openPrice;
         g_openTrades[idx].maxFavDist    = 0.0;
         g_openTrades[idx].maxAdvDist    = 0.0;
         g_openTrades[idx].openTime      = openTime;
         g_openTrades[idx].seenThisCycle = true;

         ENUM_TIMEFRAMES resolvedTradeTf = EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe);
         double atr = GetAtr14(sym, resolvedTradeTf);
         double spread = (double)SymbolInfoInteger(sym, SYMBOL_SPREAD);
         string preBars = EP_BuildCandlesJson(sym, resolvedTradeTf, 100);
         string payload = StringFormat(
            "{\"broker_ticket\":%I64d,\"symbol\":\"%s\",\"direction\":\"%s\",\"order_type\":\"MARKET\","
            "\"entry_tf\":\"%s\",\"analysis_tf\":\"%s\",\"open_time\":\"%s\",\"volume_lots\":%.4f,"
            "\"actual_entry_price\":%s,\"initial_sl\":%s,\"initial_tp\":%s,"
            "\"spread_at_entry\":%.2f,\"atr_entry\":%s,\"pre_entry_candles\":%s}",
            ticket, EP_JsonEscape(sym), g_openTrades[idx].direction,
            EP_TimeframeToString(resolvedTradeTf), EP_TimeframeToString(HTF_Analysis_Timeframe),
            EP_TimeToIso8601(EP_BrokerTimeToUtc(openTime)), vol,
            DoubleToString(openPrice, digits), DoubleToString(sl, digits), DoubleToString(tp, digits),
            spread, DoubleToString(atr, digits), preBars
         );
         string resp = "";
         EP_SendJsonRequest(ServerURL, "/ea/events/trade-opened", EA_API_Token, payload, resp, true);
         if(EnableAutoScreenshots)
            EP_CaptureAndUploadScreenshots(
               ServerURL, EA_API_Token, ticket, sym, resolvedTradeTf, HTF_Analysis_Timeframe,
               "EA_OPEN", g_openTrades[idx].direction, openTime, 0,
               openPrice, 0.0, sl, tp, vol, 0.0, 0.0, 0.0, ScreenshotTemplateName
            );
         EP_SaveTicketExcursions(AccountInfoInteger(ACCOUNT_LOGIN), g_openTrades);
      }
      else
      {
         g_openTrades[found].seenThisCycle = true;
         double pt = SymbolInfoDouble(sym, SYMBOL_POINT);
         if(pt <= 0) pt = 0.00001;
         if(MathAbs(sl - g_openTrades[found].sl) > pt ||
            MathAbs(tp - g_openTrades[found].tp) > pt ||
            MathAbs(vol - g_openTrades[found].volume) > 0.0001)
         {
            double closedVol = (vol < g_openTrades[found].volume) ? (g_openTrades[found].volume - vol) : 0.0;
            double curPrice = (g_openTrades[found].direction == "BUY") ? SymbolInfoDouble(sym, SYMBOL_BID) : SymbolInfoDouble(sym, SYMBOL_ASK);
            string modPayload = StringFormat(
               "{\"broker_ticket\":%I64d,\"event_time\":\"%s\",\"old_sl\":%s,\"new_sl\":%s,"
               "\"old_tp\":%s,\"new_tp\":%s,\"closed_volume\":%.4f,\"price_at_event\":%s}",
               ticket, EP_TimeToIso8601(TimeGMT()),
               DoubleToString(g_openTrades[found].sl, digits), DoubleToString(sl, digits),
               DoubleToString(g_openTrades[found].tp, digits), DoubleToString(tp, digits),
               closedVol, DoubleToString(curPrice, digits)
            );
            string resp = "";
            EP_SendJsonRequest(ServerURL, "/ea/events/trade-modified", EA_API_Token, modPayload, resp, true);
            g_openTrades[found].sl = sl;
            g_openTrades[found].tp = tp;
            g_openTrades[found].volume = vol;
            EP_SaveTicketExcursions(AccountInfoInteger(ACCOUNT_LOGIN), g_openTrades);
         }
      }
   }

   for(int o = 0; o < OrdersTotal(); o++)
   {
      ulong orderTicket = OrderGetTicket(o);
      if(orderTicket == 0 || !OrderSelect(orderTicket)) continue;

      long ticket = (long)orderTicket;
      string sym = OrderGetString(ORDER_SYMBOL);
      int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      if(digits <= 0) digits = 5;
      ENUM_ORDER_TYPE oType = (ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
      double vol = OrderGetDouble(ORDER_VOLUME_CURRENT);
      double price = OrderGetDouble(ORDER_PRICE_OPEN);
      double sl = OrderGetDouble(ORDER_SL);
      double tp = OrderGetDouble(ORDER_TP);

      int pFound = -1;
      for(int k = 0; k < ArraySize(g_pendings); k++)
         if(g_pendings[k].ticket == ticket) { pFound = k; break; }

      if(pFound < 0)
      {
         int idx = ArraySize(g_pendings);
         ArrayResize(g_pendings, idx + 1);
         g_pendings[idx].ticket        = ticket;
         g_pendings[idx].symbol        = sym;
         g_pendings[idx].direction     = Mql5DirectionFromOrder(oType);
         g_pendings[idx].orderType     = Mql5OrderTypeString(oType);
         g_pendings[idx].volume        = vol;
         g_pendings[idx].entryPrice    = price;
         g_pendings[idx].sl            = sl;
         g_pendings[idx].tp            = tp;
         g_pendings[idx].closestPrice  = (g_pendings[idx].direction == "BUY") ? SymbolInfoDouble(sym, SYMBOL_ASK) : SymbolInfoDouble(sym, SYMBOL_BID);
         g_pendings[idx].closestSpread = (double)SymbolInfoInteger(sym, SYMBOL_SPREAD);
         g_pendings[idx].atrAtPlace    = GetAtr14(sym, EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe));
         g_pendings[idx].placeTime     = (datetime)OrderGetInteger(ORDER_TIME_SETUP);
         g_pendings[idx].seenThisCycle = true;

         string pPayload = StringFormat(
            "{\"broker_ticket\":%I64d,\"event_action\":\"PENDING_PLACED\",\"symbol\":\"%s\","
            "\"direction\":\"%s\",\"order_type\":\"%s\",\"entry_price\":%s,\"sl\":%s,\"tp\":%s,"
            "\"volume_lots\":%.4f,\"spread_at_event\":%.2f,\"atr_entry\":%s,\"entry_tf\":\"%s\",\"event_time\":\"%s\"}",
            ticket, EP_JsonEscape(sym), g_pendings[idx].direction, g_pendings[idx].orderType,
            DoubleToString(price, digits), DoubleToString(sl, digits), DoubleToString(tp, digits),
            vol, g_pendings[idx].closestSpread, DoubleToString(g_pendings[idx].atrAtPlace, digits),
            EP_TimeframeToString(EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe)), EP_TimeToIso8601(TimeGMT())
         );
         string resp = "";
         EP_SendJsonRequest(ServerURL, "/ea/events/pending", EA_API_Token, pPayload, resp, true);
      }
      else
      {
         g_pendings[pFound].seenThisCycle = true;
         double pt = SymbolInfoDouble(sym, SYMBOL_POINT);
         if(pt <= 0) pt = 0.00001;
         if(MathAbs(price - g_pendings[pFound].entryPrice) > pt ||
            MathAbs(sl - g_pendings[pFound].sl) > pt ||
            MathAbs(tp - g_pendings[pFound].tp) > pt)
         {
            g_pendings[pFound].entryPrice = price;
            g_pendings[pFound].sl = sl;
            g_pendings[pFound].tp = tp;
            string mPayload = StringFormat(
               "{\"broker_ticket\":%I64d,\"event_action\":\"PENDING_MODIFIED\",\"symbol\":\"%s\","
               "\"direction\":\"%s\",\"order_type\":\"%s\",\"entry_price\":%s,\"sl\":%s,\"tp\":%s,"
               "\"volume_lots\":%.4f,\"event_time\":\"%s\"}",
               ticket, EP_JsonEscape(sym), g_pendings[pFound].direction, g_pendings[pFound].orderType,
               DoubleToString(price, digits), DoubleToString(sl, digits), DoubleToString(tp, digits),
               vol, EP_TimeToIso8601(TimeGMT())
            );
            string resp = "";
            EP_SendJsonRequest(ServerURL, "/ea/events/pending", EA_API_Token, mPayload, resp, true);
         }
      }
   }

   for(int i = ArraySize(g_openTrades) - 1; i >= 0; i--)
   {
      if(g_openTrades[i].seenThisCycle) continue;
      EmitClosedTradeByPosition(g_openTrades[i].ticket, g_openTrades[i]);
      int last = ArraySize(g_openTrades) - 1;
      if(i != last) g_openTrades[i] = g_openTrades[last];
      ArrayResize(g_openTrades, last);
      EP_SaveTicketExcursions(AccountInfoInteger(ACCOUNT_LOGIN), g_openTrades);
   }

   for(int p = ArraySize(g_pendings) - 1; p >= 0; p--)
   {
      if(g_pendings[p].seenThisCycle) continue;
      long ticket = g_pendings[p].ticket;
      if(HistoryOrderSelect(ticket))
      {
         ENUM_ORDER_STATE st = (ENUM_ORDER_STATE)HistoryOrderGetInteger(ticket, ORDER_STATE);
         if(st == ORDER_STATE_CANCELED || st == ORDER_STATE_EXPIRED)
         {
            int digits = (int)SymbolInfoInteger(g_pendings[p].symbol, SYMBOL_DIGITS);
            if(digits <= 0) digits = 5;
            string action = (st == ORDER_STATE_EXPIRED) ? "PENDING_EXPIRED" : "PENDING_CANCELLED";
            string cPayload = StringFormat(
               "{\"broker_ticket\":%I64d,\"event_action\":\"%s\",\"symbol\":\"%s\","
               "\"direction\":\"%s\",\"order_type\":\"%s\",\"entry_price\":%s,\"sl\":%s,\"tp\":%s,"
               "\"volume_lots\":%.4f,\"closest_market_price\":%s,\"spread_at_event\":%.2f,\"atr_entry\":%s,\"event_time\":\"%s\"}",
               ticket, action, EP_JsonEscape(g_pendings[p].symbol), g_pendings[p].direction, g_pendings[p].orderType,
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
         string sym        = EP_JsonGetString(chunks[i], "symbol", _Symbol);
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
         string sym      = EP_JsonGetString(chunks[i], "symbol", _Symbol);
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
      "{\"broker_name\":\"%s\",\"server_name\":\"%s\",\"account_number\":\"%I64d\","
      "\"platform\":\"MT5\",\"currency\":\"%s\",\"balance\":%.2f,\"equity\":%.2f,"
      "\"margin\":%.2f,\"floating_pnl\":%.2f,\"open_tickets\":%s,\"chart_symbol\":\"%s\",\"chart_spread\":%.2f}",
      EP_JsonEscape(AccountInfoString(ACCOUNT_COMPANY)),
      EP_JsonEscape(AccountInfoString(ACCOUNT_SERVER)),
      AccountInfoInteger(ACCOUNT_LOGIN),
      EP_JsonEscape(AccountInfoString(ACCOUNT_CURRENCY)),
      AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY),
      AccountInfoDouble(ACCOUNT_MARGIN), AccountInfoDouble(ACCOUNT_PROFIT),
      openTicketsJson, EP_JsonEscape(_Symbol), (double)SymbolInfoInteger(_Symbol, SYMBOL_SPREAD)
   );

   string resp = "";
   if(EP_SendJsonRequest(ServerURL, "/ea/heartbeat", EA_API_Token, body, resp, false))
   {
      g_hud.connected  = true;
      g_hud.dailyHpPct = EP_JsonGetDouble(resp, "daily_hp_remaining_pct", g_hud.dailyHpPct);
      g_hud.tiltScore  = EP_JsonGetInt(resp, "tilt_meter_score", g_hud.tiltScore);
      g_hud.hardLocked = EP_JsonGetBool(resp, "is_hard_locked", false);
      g_hud.statusText = "Synced";
      ProcessServerCommands(resp);
   }
   else
   {
      g_hud.connected  = false;
      g_hud.statusText = "Reconnecting";
   }
}

//+------------------------------------------------------------------+
//| Import MT5 closed history in enriched 15-trade OHLC batches      |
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
   // Load entry deals even for positions opened long before the requested close range.
   if(!HistorySelect(0, rangeEnd))
   {
      g_hud.statusText = "HistorySelect failed";
      Print("EdgePulse: HistorySelect failed: ", GetLastError());
      return;
   }
   int total = HistoryDealsTotal();

   EP_HistoryPosAgg positions[];
   ArrayResize(positions, 0);

   for(int i = 0; i < total; i++)
   {
      ulong dealTicket = HistoryDealGetTicket(i);
      if(dealTicket == 0) continue;
      long dealType = HistoryDealGetInteger(dealTicket, DEAL_TYPE);
      if(dealType != DEAL_TYPE_BUY && dealType != DEAL_TYPE_SELL) continue;

      long posId = HistoryDealGetInteger(dealTicket, DEAL_POSITION_ID);
      if(posId <= 0) continue;

      int idx = -1;
      for(int k = 0; k < ArraySize(positions); k++)
      {
         if(positions[k].posId == posId) { idx = k; break; }
      }
      if(idx < 0)
      {
         idx = ArraySize(positions);
         ArrayResize(positions, idx + 1);
         positions[idx].posId            = posId;
         positions[idx].entryOrderTicket = (long)HistoryDealGetInteger(dealTicket, DEAL_ORDER);
         positions[idx].symbol           = HistoryDealGetString(dealTicket, DEAL_SYMBOL);
         positions[idx].direction        = (dealType == DEAL_TYPE_BUY) ? "BUY" : "SELL";
         positions[idx].openTime         = 0;
         positions[idx].closeTime        = 0;
         positions[idx].entryPrice       = 0.0;
         positions[idx].exitPrice        = 0.0;
         positions[idx].volume           = 0.0;
         positions[idx].signedVolume     = 0.0;
         positions[idx].commission       = 0.0;
         positions[idx].swap             = 0.0;
         positions[idx].grossPnl         = 0.0;
         positions[idx].initialSl        = 0.0;
         positions[idx].initialTp        = 0.0;
         positions[idx].hasInDeal        = false;
         positions[idx].hasOutDeal       = false;
      }

      long entryFlag = HistoryDealGetInteger(dealTicket, DEAL_ENTRY);
      datetime dealTime = (datetime)HistoryDealGetInteger(dealTicket, DEAL_TIME);
      double dealPrice  = HistoryDealGetDouble(dealTicket, DEAL_PRICE);
      double dealVol    = HistoryDealGetDouble(dealTicket, DEAL_VOLUME);
      positions[idx].signedVolume += (dealType == DEAL_TYPE_BUY ? dealVol : -dealVol);

      positions[idx].commission += HistoryDealGetDouble(dealTicket, DEAL_COMMISSION);
      positions[idx].swap       += HistoryDealGetDouble(dealTicket, DEAL_SWAP);
      positions[idx].grossPnl   += HistoryDealGetDouble(dealTicket, DEAL_PROFIT);

      if(entryFlag == DEAL_ENTRY_IN || entryFlag == DEAL_ENTRY_INOUT)
      {
         if(!positions[idx].hasInDeal || dealTime < positions[idx].openTime)
         {
            positions[idx].openTime         = dealTime;
            positions[idx].entryPrice       = dealPrice;
            positions[idx].direction        = (dealType == DEAL_TYPE_BUY) ? "BUY" : "SELL";
            positions[idx].entryOrderTicket = (long)HistoryDealGetInteger(dealTicket, DEAL_ORDER);
            positions[idx].hasInDeal        = true;
         }
      }
      if(entryFlag == DEAL_ENTRY_OUT || entryFlag == DEAL_ENTRY_INOUT || entryFlag == DEAL_ENTRY_OUT_BY)
      {
         positions[idx].volume += dealVol;
         if(!positions[idx].hasOutDeal || dealTime >= positions[idx].closeTime)
         {
            positions[idx].closeTime = dealTime;
            positions[idx].exitPrice = dealPrice;
            if(!positions[idx].hasInDeal)
               positions[idx].direction = (dealType == DEAL_TYPE_SELL) ? "BUY" : "SELL";
            positions[idx].hasOutDeal = true;
         }
      }
   }

   int closedCount = 0;
   for(int k = 0; k < ArraySize(positions); k++)
   {
      if(!positions[k].hasOutDeal) continue;
      // Partial exits and reversals still open at rangeEnd are not closed trades.
      if(MathAbs(positions[k].signedVolume) > 0.00000001) continue;
      if(positions[k].closeTime < rangeStart || positions[k].closeTime > rangeEnd) continue;
      if(!positions[k].hasInDeal)
      {
         positions[k].openTime   = positions[k].closeTime;
         positions[k].entryPrice = positions[k].exitPrice;
      }
      long ordTicket = (positions[k].entryOrderTicket > 0) ? positions[k].entryOrderTicket : positions[k].posId;
      if(HistoryOrderSelect(ordTicket))
      {
         positions[k].initialSl = HistoryOrderGetDouble(ordTicket, ORDER_SL);
         positions[k].initialTp = HistoryOrderGetDouble(ordTicket, ORDER_TP);
      }
      else if(HistoryOrderSelect(positions[k].posId))
      {
         positions[k].initialSl = HistoryOrderGetDouble(positions[k].posId, ORDER_SL);
         positions[k].initialTp = HistoryOrderGetDouble(positions[k].posId, ORDER_TP);
      }
      closedCount++;
   }

   int sentTotal = 0;
   int sentBatches = 0;
   string batchItems = "";
   int batchCount = 0;
   int seenClosed = 0;
   double histBalBase = MathMax(1.0, AccountInfoDouble(ACCOUNT_BALANCE));

   for(int k = 0; k < ArraySize(positions); k++)
   {
      if(!positions[k].hasOutDeal) continue;
      if(MathAbs(positions[k].signedVolume) > 0.00000001) continue;
      if(positions[k].closeTime < rangeStart || positions[k].closeTime > rangeEnd) continue;
      seenClosed++;

      string item = EP_BuildEnrichedHistoryItemJson(
         positions[k].posId,
         positions[k].symbol,
         positions[k].direction,
         positions[k].openTime,
         positions[k].closeTime,
         positions[k].volume,
         positions[k].entryPrice,
         positions[k].exitPrice,
         positions[k].initialSl,
         positions[k].initialTp,
         positions[k].commission,
         positions[k].swap,
         positions[k].grossPnl
      );

      if(batchCount > 0) batchItems += ",";
      batchItems += item;
      batchCount++;

      if(batchCount == 15 || seenClosed == closedCount)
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

      if(EnableAutoScreenshots && MaxHistoryScreenshots > 0 && seenClosed > MathMax(0, closedCount - MaxHistoryScreenshots))
      {
         ENUM_TIMEFRAMES shotTf = EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe);
         double hNet = positions[k].grossPnl + positions[k].commission + positions[k].swap;
         double hRisk = (positions[k].initialSl > 0.0) ? MathAbs(positions[k].entryPrice - positions[k].initialSl) : 0.0;
         double hRr = (hRisk > 0.0)
            ? (((positions[k].direction == "BUY") ? (positions[k].exitPrice - positions[k].entryPrice) : (positions[k].entryPrice - positions[k].exitPrice)) / hRisk)
            : 0.0;
         double hPct = (hNet / histBalBase) * 100.0;
         EP_CaptureAndUploadScreenshots(
            ServerURL, EA_API_Token, positions[k].posId, positions[k].symbol, shotTf, HTF_Analysis_Timeframe,
            "EA_OPEN", positions[k].direction, positions[k].openTime, positions[k].closeTime,
            positions[k].entryPrice, positions[k].exitPrice, positions[k].initialSl, positions[k].initialTp,
            positions[k].volume, hNet, hPct, hRr, ScreenshotTemplateName
         );
         EP_CaptureAnnotatedShot(
            ServerURL, EA_API_Token, positions[k].posId, positions[k].symbol, shotTf,
            "EA_CLOSE_ENTRY_TF", "CLOSE", positions[k].direction, positions[k].openTime, positions[k].closeTime,
            positions[k].entryPrice, positions[k].exitPrice, positions[k].initialSl, positions[k].initialTp,
            positions[k].volume, hNet, hPct, hRr, ScreenshotTemplateName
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

   EP_LoadTicketExcursions(AccountInfoInteger(ACCOUNT_LOGIN), g_openTrades);
   EventSetMillisecondTimer(200);
   SendHeartbeat();
   g_hud.queuedCount = EP_CountQueuedItems();
   EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   EP_SaveTicketExcursions(AccountInfoInteger(ACCOUNT_LOGIN), g_openTrades);
   EP_DeleteHud();
}

void OnTick()
{
   UpdateTickExcursions();
   EnforceHardLockWatchdog();
}

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
{
   if(g_hud.hardLocked && (trans.type == TRADE_TRANSACTION_ORDER_ADD || trans.type == TRADE_TRANSACTION_POSITION || trans.type == TRADE_TRANSACTION_DEAL_ADD))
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
