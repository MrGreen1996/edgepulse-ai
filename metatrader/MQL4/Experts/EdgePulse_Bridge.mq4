//+------------------------------------------------------------------+
//|                                          EdgePulse_Bridge.mq4    |
//|                       Copyright 2026, EdgePulse AI Platform      |
//|     MT4 Real-Time Telemetry, Tick MFE/MAE, Screenshots & Lock    |
//+------------------------------------------------------------------+
#property copyright "EdgePulse AI"
#property version   "1.00"
#property strict

#include <EdgePulse_Common.mqh>

input string          ServerURL              = "https://journal.samogroup.company/api/v1";
input string          EA_API_Token           = "";
input ENUM_TIMEFRAMES HTF_Analysis_Timeframe = PERIOD_H1;
input bool            EnableAutoScreenshots  = true;
input bool            EnableHardLock         = true;
input bool            ShowOnChartHUD         = true;
input int             HUD_Scale_Pct          = 100;

EP_TrackedTrade   g_openTrades[];
EP_TrackedPending g_pendings[];
EP_HudState       g_hud;
datetime          g_lastHeartbeatAt = 0;
datetime          g_lastScanAt      = 0;
long              g_knownClosedTickets[];

//+------------------------------------------------------------------+
//| Helpers for MQL4 order type mapping                              |
//+------------------------------------------------------------------+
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
      int ticket = OrderTicket();
      if(t == OP_BUY)
      {
         double bid = MarketInfo(OrderSymbol(), MODE_BID);
         if(!OrderClose(ticket, OrderLots(), bid, 30, clrRed))
            Print("EdgePulse HardLock BUY close failed ticket=", ticket, " err=", GetLastError());
      }
      else if(t == OP_SELL)
      {
         double ask = MarketInfo(OrderSymbol(), MODE_ASK);
         if(!OrderClose(ticket, OrderLots(), ask, 30, clrRed))
            Print("EdgePulse HardLock SELL close failed ticket=", ticket, " err=", GetLastError());
      }
      else
      {
         if(!OrderDelete(ticket, clrRed))
            Print("EdgePulse HardLock pending delete failed ticket=", ticket, " err=", GetLastError());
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
      long ticket = OrderTicket();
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

            double atr = iATR(sym, (ENUM_TIMEFRAMES)Period(), 14, 1);
            double spread = MarketInfo(sym, MODE_SPREAD);
            string preBars = EP_BuildCandlesJson(sym, (ENUM_TIMEFRAMES)Period(), 100);
            string payload = StringFormat(
               "{\"broker_ticket\":%I64d,\"symbol\":\"%s\",\"direction\":\"%s\",\"order_type\":\"%s\","
               "\"entry_tf\":\"%s\",\"analysis_tf\":\"%s\",\"open_time\":\"%s\",\"volume_lots\":%.4f,"
               "\"actual_entry_price\":%s,\"initial_sl\":%s,\"initial_tp\":%s,"
               "\"spread_at_entry\":%.2f,\"atr_entry\":%s,\"pre_entry_candles\":%s}",
               ticket, EP_JsonEscape(sym), g_openTrades[idx].direction, g_openTrades[idx].orderType,
               EP_TimeframeToString((ENUM_TIMEFRAMES)Period()), EP_TimeframeToString(HTF_Analysis_Timeframe),
               EP_TimeToIso8601(OrderOpenTime()), OrderLots(),
               DoubleToString(OrderOpenPrice(), digits),
               DoubleToString(OrderStopLoss(), digits),
               DoubleToString(OrderTakeProfit(), digits),
               spread, DoubleToString(atr, digits), preBars
            );
            string resp = "";
            EP_SendJsonRequest(ServerURL, "/ea/events/trade-opened", EA_API_Token, payload, resp, true);
            if(EnableAutoScreenshots)
               EP_CaptureAndUploadScreenshots(ServerURL, EA_API_Token, ticket, sym, (ENUM_TIMEFRAMES)Period(), HTF_Analysis_Timeframe, "EA_OPEN");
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
            g_pendings[idx].atrAtPlace    = iATR(sym, (ENUM_TIMEFRAMES)Period(), 14, 1);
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
               EP_TimeframeToString((ENUM_TIMEFRAMES)Period()),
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

   // Detect closed market trades
   for(int i = ArraySize(g_openTrades) - 1; i >= 0; i--)
   {
      if(g_openTrades[i].seenThisCycle) continue;
      long ticket = g_openTrades[i].ticket;
      if(OrderSelect((int)ticket, SELECT_BY_TICKET, MODE_HISTORY) && OrderCloseTime() > 0)
      {
         string sym = OrderSymbol();
         int digits = (int)MarketInfo(sym, MODE_DIGITS);
         if(digits <= 0) digits = 5;
         double pipSize = EP_GetPipSize(sym);
         double mfePips = g_openTrades[i].maxFavDist / pipSize;
         double maePips = g_openTrades[i].maxAdvDist / pipSize;
         double grossPnl = OrderProfit();
         double netPnl = OrderProfit() + OrderCommission() + OrderSwap();
         double atrExit = iATR(sym, (ENUM_TIMEFRAMES)Period(), 14, 1);
         string inBars = EP_BuildCandlesJson(sym, (ENUM_TIMEFRAMES)Period(), 100, g_openTrades[i].openTime);

         string cPayload = StringFormat(
            "{\"broker_ticket\":%I64d,\"close_time\":\"%s\",\"exit_price\":%s,"
            "\"gross_pnl\":%.2f,\"net_pnl\":%.2f,\"commission\":%.2f,\"swap\":%.2f,"
            "\"mfe_pips\":%.2f,\"mae_pips\":%.2f,\"mfe_price_distance\":%s,\"mae_price_distance\":%s,"
            "\"atr_exit\":%s,\"final_sl\":%s,\"final_tp\":%s,\"in_trade_candles\":%s}",
            ticket, EP_TimeToIso8601(OrderCloseTime()), DoubleToString(OrderClosePrice(), digits),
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
            EP_CaptureAndUploadScreenshots(ServerURL, EA_API_Token, ticket, sym, (ENUM_TIMEFRAMES)Period(), HTF_Analysis_Timeframe, "EA_CLOSE");
         MarkTicketKnownClosed(ticket);
      }

      // Remove from active open tracking
      int last = ArraySize(g_openTrades) - 1;
      if(i != last) g_openTrades[i] = g_openTrades[last];
      ArrayResize(g_openTrades, last);
      EP_SaveTicketExcursions((long)AccountNumber(), g_openTrades);
   }

   // Detect cancelled / expired pendings (that didn't become open trades)
   for(int p = ArraySize(g_pendings) - 1; p >= 0; p--)
   {
      if(g_pendings[p].seenThisCycle) continue;
      long ticket = g_pendings[p].ticket;
      bool becameOpen = false;
      for(int j = 0; j < ArraySize(g_openTrades); j++)
         if(g_openTrades[j].ticket == ticket) { becameOpen = true; break; }

      if(!becameOpen && OrderSelect((int)ticket, SELECT_BY_TICKET, MODE_HISTORY))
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
//| Process server commands returned from heartbeat                  |
//+------------------------------------------------------------------+
void ProcessServerCommands(string hbResponse)
{
   int pos = 0;
   while(true)
   {
      int idKey = StringFind(hbResponse, "\"command_type\":", pos);
      if(idKey < 0) break;
      int objStart = idKey;
      while(objStart > pos && StringGetCharacter(hbResponse, objStart) != '{') objStart--;
      int objEnd = StringFind(hbResponse, "}", idKey);
      if(objEnd < 0) break;
      string chunk = StringSubstr(hbResponse, objStart, objEnd - objStart + 1);
      string cmdId = EP_JsonGetString(chunk, "id", "");
      string cmdType = EP_JsonGetString(chunk, "command_type", "");

      if(cmdType == "HARD_LOCK_CLOSE_ALL" || cmdType == "ENABLE_LOCK")
      {
         g_hud.hardLocked = true;
         EnforceHardLockWatchdog();
      }
      else if(cmdType == "DISABLE_LOCK")
      {
         g_hud.hardLocked = false;
      }

      if(cmdId != "")
      {
         string ackResp = "";
         EP_SendJsonRequest(ServerURL, "/ea/commands/" + cmdId + "/ack", EA_API_Token,
                            "{\"status\":\"ACKED\"}", ackResp, false);
      }
      pos = objEnd + 1;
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
      openTicketsJson += IntegerToString((int)g_openTrades[i].ticket);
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
//| Upload closed broker history in 50-trade batches                 |
//+------------------------------------------------------------------+
void ImportClosedHistoryBatches()
{
   int total = OrdersHistoryTotal();
   int sentTotal = 0;
   string batchItems = "";
   int batchCount = 0;

   for(int i = 0; i < total; i++)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY)) continue;
      int type = OrderType();
      if(type != OP_BUY && type != OP_SELL) continue;

      string sym = OrderSymbol();
      int digits = (int)MarketInfo(sym, MODE_DIGITS);
      if(digits <= 0) digits = 5;
      double net = OrderProfit() + OrderCommission() + OrderSwap();
      string item = StringFormat(
         "{\"broker_ticket\":%d,\"symbol\":\"%s\",\"direction\":\"%s\",\"order_type\":\"MARKET\","
         "\"open_time\":\"%s\",\"close_time\":\"%s\",\"volume_lots\":%.4f,"
         "\"actual_entry_price\":%s,\"exit_price\":%s,\"initial_sl\":%s,\"initial_tp\":%s,"
         "\"commission\":%.2f,\"swap\":%.2f,\"gross_pnl\":%.2f,\"net_pnl\":%.2f}",
         OrderTicket(), EP_JsonEscape(sym), (type == OP_BUY ? "BUY" : "SELL"),
         EP_TimeToIso8601(OrderOpenTime()), EP_TimeToIso8601(OrderCloseTime()), OrderLots(),
         DoubleToString(OrderOpenPrice(), digits), DoubleToString(OrderClosePrice(), digits),
         DoubleToString(OrderStopLoss(), digits), DoubleToString(OrderTakeProfit(), digits),
         OrderCommission(), OrderSwap(), OrderProfit(), net
      );

      if(batchCount > 0) batchItems += ",";
      batchItems += item;
      batchCount++;

      if(batchCount == 50 || i == total - 1)
      {
         string payload = "{\"trades\":[" + batchItems + "]}";
         string resp = "";
         if(EP_SendJsonRequest(ServerURL, "/ea/history-import", EA_API_Token, payload, resp, true))
            sentTotal += batchCount;
         batchItems = "";
         batchCount = 0;
      }
   }
   g_hud.statusText = StringFormat("Imported %d", sentTotal);
   EP_RenderHud(ShowOnChartHUD, HUD_Scale_Pct, g_hud);
}

//+------------------------------------------------------------------+
//| EA lifecycle handlers                                            |
//+------------------------------------------------------------------+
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
