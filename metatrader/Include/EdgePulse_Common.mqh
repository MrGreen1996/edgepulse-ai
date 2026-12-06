//+------------------------------------------------------------------+
//|                                            EdgePulse_Common.mqh  |
//|                       Copyright 2026, EdgePulse AI Platform      |
//|  Shared JSON, WebRequest, Offline Queue, MFE/MAE, Screenshots    |
//+------------------------------------------------------------------+
#ifndef __EDGEPULSE_COMMON_MQH__
#define __EDGEPULSE_COMMON_MQH__

#property strict

#define EP_HUD_PREFIX      "EP_HUD_"
#define EP_QUEUE_DIR       "EdgePulseQueue"
#define EP_STATE_DIR       "EdgePulseState"
#define EP_MEDIA_DIR       "EdgePulseMedia"
#define EP_TEMP_SNAP_DIR   "EdgePulseTemp"

struct EP_TrackedTrade
{
   long     ticket;
   string   symbol;
   string   direction;
   string   orderType;
   double   volume;
   double   entryPrice;
   double   sl;
   double   tp;
   double   highWaterMark;
   double   lowWaterMark;
   double   maxFavDist;
   double   maxAdvDist;
   datetime openTime;
   bool     seenThisCycle;
};

struct EP_TrackedPending
{
   long     ticket;
   string   symbol;
   string   direction;
   string   orderType;
   double   volume;
   double   entryPrice;
   double   sl;
   double   tp;
   double   closestPrice;
   double   closestSpread;
   double   atrAtPlace;
   datetime placeTime;
   bool     seenThisCycle;
};

struct EP_HudState
{
   bool     minimized;
   bool     connected;
   double   dailyHpPct;
   int      tiltScore;
   bool     hardLocked;
   string   hardLockUntil;
   string   activeSetup;
   int      queuedCount;
   string   statusText;
};

int      g_epQueueSeq            = 0;
datetime g_epNextRetryAt         = 0;
int      g_epRetryAttempt        = 0;
long     g_epCachedBrokerOffsetSec = 0;
bool     g_epHasBrokerOffset     = false;

//+------------------------------------------------------------------+
//| Convert broker server time to true UTC using weekend-safe cache  |
//+------------------------------------------------------------------+
datetime EP_BrokerTimeToUtc(datetime brokerTime)
{
   if(brokerTime <= 0) return TimeGMT();
   long rawOffset = (long)TimeCurrent() - (long)TimeGMT();
   if(rawOffset >= -43200 && rawOffset <= 50400)
   {
      g_epCachedBrokerOffsetSec = (long)(MathRound((double)rawOffset / 900.0) * 900.0);
      g_epHasBrokerOffset = true;
   }
   long effectiveOffset = g_epHasBrokerOffset ? g_epCachedBrokerOffsetSec : 0;
   return (datetime)((long)brokerTime - effectiveOffset);
}

datetime EP_UtcToBrokerTime(datetime utcTime)
{
   if(utcTime <= 0) return TimeCurrent();
   long rawOffset = (long)TimeCurrent() - (long)TimeGMT();
   if(rawOffset >= -43200 && rawOffset <= 50400)
   {
      g_epCachedBrokerOffsetSec = (long)(MathRound((double)rawOffset / 900.0) * 900.0);
      g_epHasBrokerOffset = true;
   }
   long effectiveOffset = g_epHasBrokerOffset ? g_epCachedBrokerOffsetSec : 0;
   return (datetime)((long)utcTime + effectiveOffset);
}

//+------------------------------------------------------------------+
//| Format UTC datetime to ISO-8601 string                           |
//+------------------------------------------------------------------+
string EP_TimeToIso8601(datetime utcTime)
{
   if(utcTime <= 0) utcTime = TimeGMT();
   MqlDateTime dt;
   TimeToStruct(utcTime, dt);
   return StringFormat("%04d-%02d-%02dT%02d:%02d:%02dZ",
                       dt.year, dt.mon, dt.day, dt.hour, dt.min, dt.sec);
}

//+------------------------------------------------------------------+
//| Escape string safely for JSON                                    |
//+------------------------------------------------------------------+
string EP_JsonEscape(string src)
{
   string out = "";
   for(int i = 0; i < StringLen(src); i++)
   {
      ushort ch = StringGetCharacter(src, i);
      if(ch == '"') out += "\\\"";
      else if(ch == '\\') out += "\\\\";
      else if(ch < 32) out += StringFormat("\\u%04x", (uint)ch);
      else out += StringSubstr(src, i, 1);
   }
   return out;
}

bool EP_ResolveHistoryDateRange(bool useCustom, datetime configuredStart, datetime configuredEnd,
                                int historyDays, datetime &rangeStart, datetime &rangeEnd)
{
   if(useCustom)
   {
      rangeStart = configuredStart;
      rangeEnd = configuredEnd;
      if(rangeStart < 0 || rangeStart >= rangeEnd)
      {
         Print("EdgePulse: Invalid history date range. HistoryImportStartDate must precede HistoryImportEndDate.");
         return false;
      }
   }
   else
   {
      rangeEnd = TimeCurrent();
      rangeStart = (datetime)MathMax(0, (long)rangeEnd - (long)MathMax(1, historyDays) * 86400);
   }
   return true;
}

ENUM_TIMEFRAMES EP_ResolveTradeScreenshotTF(ENUM_TIMEFRAMES configuredTf)
{
   return (configuredTf == PERIOD_CURRENT) ? (ENUM_TIMEFRAMES)_Period : configuredTf;
}

//+------------------------------------------------------------------+
//| Convert ENUM_TIMEFRAMES to canonical string                      |
//+------------------------------------------------------------------+
string EP_TimeframeToString(ENUM_TIMEFRAMES tf)
{
   if(tf == PERIOD_CURRENT) tf = (ENUM_TIMEFRAMES)Period();
   switch(tf)
   {
#ifdef __MQL5__
      case PERIOD_M2:  return "M2";
      case PERIOD_M3:  return "M3";
      case PERIOD_M4:  return "M4";
      case PERIOD_M6:  return "M6";
      case PERIOD_M10: return "M10";
      case PERIOD_M12: return "M12";
      case PERIOD_M20: return "M20";
      case PERIOD_H2:  return "H2";
      case PERIOD_H3:  return "H3";
      case PERIOD_H6:  return "H6";
      case PERIOD_H8:  return "H8";
      case PERIOD_H12: return "H12";
#endif
      case PERIOD_M1:  return "M1";
      case PERIOD_M5:  return "M5";
      case PERIOD_M15: return "M15";
      case PERIOD_M30: return "M30";
      case PERIOD_H1:  return "H1";
      case PERIOD_H4:  return "H4";
      case PERIOD_D1:  return "D1";
      case PERIOD_W1:  return "W1";
      case PERIOD_MN1: return "MN1";
      default:         return "M" + IntegerToString(MathMax(1, PeriodSeconds(tf) / 60));
   }
}

ENUM_TIMEFRAMES EP_StringToTimeframe(string tfStr)
{
   string upper = tfStr;
   StringToUpper(upper);
#ifdef __MQL5__
   if(upper == "M2") return PERIOD_M2;
   if(upper == "M3") return PERIOD_M3;
   if(upper == "M4") return PERIOD_M4;
   if(upper == "M6") return PERIOD_M6;
   if(upper == "M10") return PERIOD_M10;
   if(upper == "M12") return PERIOD_M12;
   if(upper == "M20") return PERIOD_M20;
   if(upper == "H2") return PERIOD_H2;
   if(upper == "H3") return PERIOD_H3;
   if(upper == "H6") return PERIOD_H6;
   if(upper == "H8") return PERIOD_H8;
   if(upper == "H12") return PERIOD_H12;
#endif
   if(upper == "M1")  return PERIOD_M1;
   if(upper == "M5")  return PERIOD_M5;
   if(upper == "M15") return PERIOD_M15;
   if(upper == "M30") return PERIOD_M30;
   if(upper == "H1")  return PERIOD_H1;
   if(upper == "H4")  return PERIOD_H4;
   if(upper == "D1")  return PERIOD_D1;
   if(upper == "W1")  return PERIOD_W1;
   if(upper == "MN1") return PERIOD_MN1;
   return PERIOD_M15;
}

//+------------------------------------------------------------------+
//| Convert price excursion to pips cleanly                          |
//+------------------------------------------------------------------+
double EP_GetPipSize(string symbol)
{
   string upper = symbol;
   StringToUpper(upper);
   if(StringFind(upper, "JPY") >= 0) return 0.01;
   if(StringFind(upper, "XAU") >= 0 || StringFind(upper, "GOLD") >= 0) return 0.1;
   if(StringFind(upper, "XAG") >= 0) return 0.01;
   if(StringFind(upper, "US30") >= 0 || StringFind(upper, "NAS100") >= 0 ||
      StringFind(upper, "US500") >= 0 || StringFind(upper, "BTC") >= 0) return 1.0;
   return 0.0001;
}

//+------------------------------------------------------------------+
//| Build OHLCV JSON array for a symbol and timeframe                |
//+------------------------------------------------------------------+
string EP_BuildCandlesJson(string symbol, ENUM_TIMEFRAMES tf, int count, datetime afterBrokerTime = 0)
{
   string tfStr = EP_TimeframeToString(tf);
   int available = Bars(symbol, tf);
   if(available <= 1) return "[]";
   int limit = MathMin(count, available - 1);
   if(limit <= 0) return "[]";

   string arr = "[";
   int added = 0;
   for(int shift = limit; shift >= 1; shift--)
   {
      datetime barTime = iTime(symbol, tf, shift);
      if(afterBrokerTime > 0 && barTime < afterBrokerTime) continue;
      double o = iOpen(symbol, tf, shift);
      double h = iHigh(symbol, tf, shift);
      double l = iLow(symbol, tf, shift);
      double c = iClose(symbol, tf, shift);
      long   v = (long)iVolume(symbol, tf, shift);
      int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
      if(digits <= 0) digits = 5;

      string item = StringFormat(
         "{\"timeframe\":\"%s\",\"bar_time\":\"%s\",\"open\":%s,\"high\":%s,\"low\":%s,\"close\":%s,\"tick_volume\":%I64d}",
         tfStr,
         EP_TimeToIso8601(EP_BrokerTimeToUtc(barTime)),
         DoubleToString(o, digits),
         DoubleToString(h, digits),
         DoubleToString(l, digits),
         DoubleToString(c, digits),
         v
      );
      if(added > 0) arr += ",";
      arr += item;
      added++;
   }
   arr += "]";
   return arr;
}

//+------------------------------------------------------------------+
//| Minimal deterministic JSON field extractors                      |
//+------------------------------------------------------------------+
string EP_JsonExtractRawValue(string json, string key)
{
   string needle = "\"" + key + "\":";
   int idx = StringFind(json, needle);
   if(idx < 0) return "";
   int pos = idx + StringLen(needle);
   int len = StringLen(json);
   while(pos < len && (StringGetCharacter(json, pos) == ' ' || StringGetCharacter(json, pos) == '\t'))
      pos++;
   if(pos >= len) return "";

   ushort first = StringGetCharacter(json, pos);
   if(first == '"')
   {
      int start = pos + 1;
      int cur = start;
      while(cur < len)
      {
         ushort ch = StringGetCharacter(json, cur);
         if(ch == '"' && StringGetCharacter(json, cur - 1) != '\\')
            return StringSubstr(json, start, cur - start);
         cur++;
      }
      return "";
   }
   int end = pos;
   while(end < len)
   {
      ushort ch = StringGetCharacter(json, end);
      if(ch == ',' || ch == '}' || ch == ']' || ch == ' ') break;
      end++;
   }
   return StringSubstr(json, pos, end - pos);
}

double EP_JsonGetDouble(string json, string key, double fallback)
{
   string v = EP_JsonExtractRawValue(json, key);
   if(v == "" || v == "null") return fallback;
   return StringToDouble(v);
}

int EP_JsonGetInt(string json, string key, int fallback)
{
   string v = EP_JsonExtractRawValue(json, key);
   if(v == "" || v == "null") return fallback;
   return (int)StringToInteger(v);
}

long EP_JsonGetLong(string json, string key, long fallback)
{
   string v = EP_JsonExtractRawValue(json, key);
   if(v == "" || v == "null") return fallback;
   return (long)StringToInteger(v);
}

bool EP_JsonGetBool(string json, string key, bool fallback)
{
   string v = EP_JsonExtractRawValue(json, key);
   if(v == "true") return true;
   if(v == "false") return false;
   return fallback;
}

string EP_JsonGetString(string json, string key, string fallback)
{
   string v = EP_JsonExtractRawValue(json, key);
   if(v == "" || v == "null") return fallback;
   return v;
}

//+------------------------------------------------------------------+
//| Balanced brace-depth command array extractor                     |
//+------------------------------------------------------------------+
int EP_ExtractCommandChunks(string hbResponse, string &chunks[])
{
   ArrayResize(chunks, 0);
   int keyPos = StringFind(hbResponse, "\"commands\":");
   if(keyPos < 0) return 0;

   int len = StringLen(hbResponse);
   int pos = keyPos + StringLen("\"commands\":");
   while(pos < len && StringGetCharacter(hbResponse, pos) != '[')
   {
      ushort c = StringGetCharacter(hbResponse, pos);
      if(c != ' ' && c != '\t' && c != '\r' && c != '\n') return 0;
      pos++;
   }
   if(pos >= len) return 0;
   pos++; // step past '['

   bool inString = false;
   bool escaped  = false;
   int  depth    = 0;
   int  objStart = -1;

   for(int i = pos; i < len; i++)
   {
      ushort ch = StringGetCharacter(hbResponse, i);
      if(inString)
      {
         if(escaped)
         {
            escaped = false;
         }
         else if(ch == '\\')
         {
            escaped = true;
         }
         else if(ch == '"')
         {
            inString = false;
         }
         continue;
      }

      if(ch == '"')
      {
         inString = true;
      }
      else if(ch == '{')
      {
         if(depth == 0) objStart = i;
         depth++;
      }
      else if(ch == '}')
      {
         if(depth > 0)
         {
            depth--;
            if(depth == 0 && objStart >= 0)
            {
               int n = ArraySize(chunks);
               ArrayResize(chunks, n + 1);
               chunks[n] = StringSubstr(hbResponse, objStart, i - objStart + 1);
               objStart = -1;
            }
         }
      }
      else if(ch == ']' && depth == 0)
      {
         break;
      }
   }
   return ArraySize(chunks);
}

//+------------------------------------------------------------------+
//| Append UTF-8 string bytes without trailing null byte             |
//+------------------------------------------------------------------+
void EP_AppendStringBytes(uchar &dst[], string text)
{
   if(StringLen(text) == 0) return;
   uchar tmp[];
   int n = StringToCharArray(text, tmp, 0, -1, CP_UTF8);
   if(n <= 1) return;
   int payloadLen = n - 1;
   int cur = ArraySize(dst);
   ArrayResize(dst, cur + payloadLen);
   ArrayCopy(dst, tmp, cur, 0, payloadLen);
}

void EP_AppendRawBytes(uchar &dst[], const uchar &src[])
{
   int add = ArraySize(src);
   if(add <= 0) return;
   int cur = ArraySize(dst);
   ArrayResize(dst, cur + add);
   ArrayCopy(dst, src, cur, 0, add);
}

//+------------------------------------------------------------------+
//| Queue failed request into FILE_COMMON\EdgePulseQueue\            |
//+------------------------------------------------------------------+
void EP_QueueFailedItem(string kind, string endpoint, string meta1, string meta2, string meta3, string payload)
{
   FolderCreate(EP_QUEUE_DIR, FILE_COMMON);
   g_epQueueSeq++;
   string fname = StringFormat("%s\\q_%I64d_%I64d_%u_%d.epq", EP_QUEUE_DIR, (long)TimeGMT(), ChartID(), GetTickCount(), g_epQueueSeq);
   int h = FileOpen(fname, FILE_WRITE|FILE_TXT|FILE_COMMON|FILE_ANSI, '\n', CP_UTF8);
   if(h == INVALID_HANDLE)
   {
      Print("EdgePulse CRITICAL: offline queue write failed, error ", GetLastError(), " endpoint ", endpoint);
      return;
   }
   FileWriteString(h, kind + "\n");
   FileWriteString(h, endpoint + "\n");
   FileWriteString(h, meta1 + "\n");
   FileWriteString(h, meta2 + "\n");
   FileWriteString(h, meta3 + "\n");
   FileWriteString(h, payload);
   FileClose(h);
}

//+------------------------------------------------------------------+
//| Count queued items in FILE_COMMON\EdgePulseQueue\                |
//+------------------------------------------------------------------+
int EP_CountQueuedItems()
{
   string fname = "";
   long search = FileFindFirst(EP_QUEUE_DIR + "\\*.epq", fname, FILE_COMMON);
   if(search == INVALID_HANDLE) return 0;
   int cnt = 0;
   do
   {
      if(fname != "") cnt++;
   }
   while(FileFindNext(search, fname));
   FileFindClose(search);
   return cnt;
}

//+------------------------------------------------------------------+
//| Perform JSON POST request via WebRequest (safe multi-byte UTF-8) |
//+------------------------------------------------------------------+
bool EP_SendJsonRequest(string baseUrl, string endpoint, string token, string jsonBody, string &responseOut, bool allowQueue = true)
{
   responseOut = "";
   string url = baseUrl;
   if(StringSubstr(url, StringLen(url) - 1, 1) == "/")
      url = StringSubstr(url, 0, StringLen(url) - 1);
   url += endpoint;

   string headers = "Content-Type: application/json\r\nX-EA-Token: " + token + "\r\n";
   uchar postData[];
   int len = StringToCharArray(jsonBody, postData, 0, -1, CP_UTF8);
   if(len > 0) ArrayResize(postData, len - 1);

   uchar resultData[];
   string resultHeaders = "";
   ResetLastError();
   int code = WebRequest("POST", url, headers, 4000, postData, resultData, resultHeaders);
   if(ArraySize(resultData) > 0)
      responseOut = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);

   if(code >= 200 && code < 300)
   {
      g_epRetryAttempt = 0;
      g_epNextRetryAt  = 0;
      return true;
   }

   int requestError = GetLastError();
   Print("EdgePulse WebRequest failed: endpoint=", endpoint, " HTTP=", code, " terminal_error=", requestError);
   if(requestError == 4060 || requestError == 4014)
      Print("EdgePulse: Enable WebRequest for ", baseUrl, " in Tools > Options > Expert Advisors; requests are unavailable in Strategy Tester.");
   if(requestError == 5203)
      Print("EdgePulse: Connection failed (5203). Check network, TLS certificate and the server allowlist; payload retained in offline queue.");
   if(allowQueue)
      EP_QueueFailedItem("JSON", endpoint, "", "", "", jsonBody);
   return false;
}

//+------------------------------------------------------------------+
//| Perform Multipart PNG Upload from FILE_COMMON path               |
//+------------------------------------------------------------------+
bool EP_SendMultipartImage(string baseUrl, string token, long ticket, string mediaType, string timeframe, datetime capturedAtUtc, string commonFilePath, bool allowQueue = true)
{
   int fh = FileOpen(commonFilePath, FILE_READ|FILE_BIN|FILE_COMMON);
   if(fh == INVALID_HANDLE) return false;
   int fsize = (int)FileSize(fh);
   if(fsize <= 0)
   {
      FileClose(fh);
      return false;
   }
   uchar imgBytes[];
   ArrayResize(imgBytes, fsize);
   FileReadArray(fh, imgBytes, 0, fsize);
   FileClose(fh);

   string boundary = "----EdgePulseBoundary" + IntegerToString((long)GetTickCount());
   uchar body[];
   ArrayResize(body, 0);

   string fields =
      "--" + boundary + "\r\nContent-Disposition: form-data; name=\"broker_ticket\"\r\n\r\n" + IntegerToString(ticket) + "\r\n" +
      "--" + boundary + "\r\nContent-Disposition: form-data; name=\"media_type\"\r\n\r\n" + mediaType + "\r\n" +
      "--" + boundary + "\r\nContent-Disposition: form-data; name=\"timeframe\"\r\n\r\n" + timeframe + "\r\n" +
      "--" + boundary + "\r\nContent-Disposition: form-data; name=\"captured_at\"\r\n\r\n" + EP_TimeToIso8601(capturedAtUtc) + "\r\n" +
      "--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"chart.png\"\r\nContent-Type: image/png\r\n\r\n";

   EP_AppendStringBytes(body, fields);
   EP_AppendRawBytes(body, imgBytes);
   EP_AppendStringBytes(body, "\r\n--" + boundary + "--\r\n");

   string url = baseUrl;
   if(StringSubstr(url, StringLen(url) - 1, 1) == "/")
      url = StringSubstr(url, 0, StringLen(url) - 1);
   url += "/ea/media/upload";

   string headers = "Content-Type: multipart/form-data; boundary=" + boundary + "\r\nX-EA-Token: " + token + "\r\n";
   uchar resultData[];
   string resultHeaders = "";
   int code = WebRequest("POST", url, headers, 8000, body, resultData, resultHeaders);
   if(code >= 200 && code < 300)
   {
      FileDelete(commonFilePath, FILE_COMMON);
      return true;
   }

   if(allowQueue)
      EP_QueueFailedItem("MEDIA", "/ea/media/upload", IntegerToString(ticket), mediaType, timeframe, commonFilePath);
   return false;
}

//+------------------------------------------------------------------+
//| Flush offline queue with exponential backoff                     |
//+------------------------------------------------------------------+
void EP_FlushOfflineQueue(string baseUrl, string token, int maxPerTick = 3)
{
   if(g_epNextRetryAt > 0 && TimeGMT() < g_epNextRetryAt) return;

   string files[];
   string fname = "";
   long search = FileFindFirst(EP_QUEUE_DIR + "\\*.epq", fname, FILE_COMMON);
   if(search == INVALID_HANDLE) return;
   do
   {
      if(fname != "")
      {
         int sz = ArraySize(files);
         ArrayResize(files, sz + 1);
         files[sz] = EP_QUEUE_DIR + "\\" + fname;
      }
   }
   while(FileFindNext(search, fname) && ArraySize(files) < maxPerTick);
   FileFindClose(search);

   for(int i = 0; i < ArraySize(files); i++)
   {
      int h = FileOpen(files[i], FILE_READ|FILE_TXT|FILE_COMMON|FILE_ANSI, '\n', CP_UTF8);
      if(h == INVALID_HANDLE) continue;
      string kind     = FileReadString(h);
      string endpoint = FileReadString(h);
      string meta1    = FileReadString(h);
      string meta2    = FileReadString(h);
      string meta3    = FileReadString(h);
      string payload  = "";
      while(!FileIsEnding(h))
      {
         string line = FileReadString(h);
         if(payload != "") payload += "\n";
         payload += line;
      }
      FileClose(h);

      bool ok = false;
      string resp = "";
      if(kind == "JSON")
         ok = EP_SendJsonRequest(baseUrl, endpoint, token, payload, resp, false);
      else if(kind == "MEDIA")
         ok = EP_SendMultipartImage(baseUrl, token, StringToInteger(meta1), meta2, meta3, TimeGMT(), payload, false);

      if(ok)
      {
         FileDelete(files[i], FILE_COMMON);
         g_epRetryAttempt = 0;
         g_epNextRetryAt  = 0;
      }
      else
      {
         g_epRetryAttempt = MathMin(6, g_epRetryAttempt + 1);
         int backoffSec = (int)MathPow(2, g_epRetryAttempt);
         g_epNextRetryAt = TimeGMT() + backoffSec;
         break;
      }
   }
}

//+------------------------------------------------------------------+
//| Copy terminal Files\ image into FILE_COMMON\EdgePulseMedia\      |
//+------------------------------------------------------------------+
bool EP_MoveLocalShotToCommon(string localRelPath, string commonRelPath)
{
   FolderCreate(EP_MEDIA_DIR, FILE_COMMON);
   int src = FileOpen(localRelPath, FILE_READ|FILE_BIN);
   if(src == INVALID_HANDLE) return false;
   int sz = (int)FileSize(src);
   if(sz <= 0)
   {
      FileClose(src);
      return false;
   }
   uchar buf[];
   ArrayResize(buf, sz);
   FileReadArray(src, buf, 0, sz);
   FileClose(src);

   int dst = FileOpen(commonRelPath, FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(dst == INVALID_HANDLE) return false;
   FileWriteArray(dst, buf, 0, sz);
   FileClose(dst);
   FileDelete(localRelPath);
   return true;
}

//+------------------------------------------------------------------+
//| Clean dark institutional chart style for dedicated shot charts   |
//+------------------------------------------------------------------+
void EP_ShotCreateRect(long chartId, string name, int x, int y, int w, int h, color bg, color border)
{
   if(ObjectFind(chartId, name) < 0)
      ObjectCreate(chartId, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(chartId, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(chartId, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(chartId, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(chartId, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(chartId, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(chartId, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(chartId, name, OBJPROP_COLOR, border);
   ObjectSetInteger(chartId, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(chartId, name, OBJPROP_BACK, false);
   ObjectSetInteger(chartId, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(chartId, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(chartId, name, OBJPROP_ZORDER, 20);
}

void EP_ShotCreateLabel(long chartId, string name, int x, int y, string text, color clr, int fontSize, string font = "Segoe UI")
{
   if(ObjectFind(chartId, name) < 0)
      ObjectCreate(chartId, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(chartId, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(chartId, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(chartId, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(chartId, name, OBJPROP_TEXT, text);
   ObjectSetInteger(chartId, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(chartId, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetString(chartId, name, OBJPROP_FONT, font);
   ObjectSetInteger(chartId, name, OBJPROP_BACK, false);
   ObjectSetInteger(chartId, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(chartId, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(chartId, name, OBJPROP_ZORDER, 21);
}

void EP_ShotSetNonRay(long chartId, string name)
{
#ifdef __MQL5__
   ObjectSetInteger(chartId, name, OBJPROP_RAY_RIGHT, false);
#else
   ObjectSetInteger(chartId, name, OBJPROP_RAY, false);
   ObjectSetInteger(chartId, name, OBJPROP_RAY_RIGHT, false);
#endif
}

void EP_ApplyCleanChartStyle(long chartId)
{
   if(chartId <= 0) return;
   ChartSetInteger(chartId, CHART_MODE, CHART_CANDLES);
   ChartSetInteger(chartId, CHART_COLOR_BACKGROUND, C'11,15,25');
   ChartSetInteger(chartId, CHART_COLOR_FOREGROUND, C'148,163,184');
   ChartSetInteger(chartId, CHART_COLOR_GRID, C'24,33,49');
   ChartSetInteger(chartId, CHART_SHOW_GRID, false);
   ChartSetInteger(chartId, CHART_SHOW_PERIOD_SEP, false);
   ChartSetInteger(chartId, CHART_SHOW_OHLC, false);
   ChartSetInteger(chartId, CHART_SHOW_ASK_LINE, false);
   ChartSetInteger(chartId, CHART_SHOW_BID_LINE, true);
   ChartSetInteger(chartId, CHART_SHOW_TRADE_LEVELS, false);
   ChartSetInteger(chartId, CHART_SHOW_VOLUMES, CHART_VOLUME_HIDE);
   ChartSetInteger(chartId, CHART_COLOR_CANDLE_BULL, C'16,185,129');
   ChartSetInteger(chartId, CHART_COLOR_CHART_UP, C'16,185,129');
   ChartSetInteger(chartId, CHART_COLOR_CANDLE_BEAR, C'239,68,68');
   ChartSetInteger(chartId, CHART_COLOR_CHART_DOWN, C'239,68,68');
   ChartSetInteger(chartId, CHART_SCALE, 3);
   ChartSetInteger(chartId, CHART_SHIFT, true);
   ChartSetDouble(chartId, CHART_SHIFT_SIZE, 18.0);
   ChartSetInteger(chartId, CHART_AUTOSCROLL, false);
}

//+------------------------------------------------------------------+
//| Position dedicated background chart cleanly over target trade    |
//+------------------------------------------------------------------+
void EP_NavigateChartToTrade(long chartId, string symbol, ENUM_TIMEFRAMES tf, datetime anchorBrokerTime, int barsAfterAnchor = 14)
{
   if(chartId <= 0) return;
   ChartSetInteger(chartId, CHART_AUTOSCROLL, false);
   datetime warm = iTime(symbol, tf, 0);
   int anchorShift = EP_FindBarShiftByTime(symbol, tf, anchorBrokerTime);
   if(anchorShift < 0 || anchorBrokerTime <= 0)
   {
      ChartNavigate(chartId, CHART_END, 0);
   }
   else
   {
      int targetRightShift = MathMax(0, anchorShift - barsAfterAnchor);
      ChartNavigate(chartId, CHART_END, -targetRightShift);
   }
   ChartRedraw(chartId);
   Sleep(120);
}

// Frame entry context, the full closed trade, or the latest post-exit bars.
void EP_ShiftChartForTradeContext(long chartId, string symbol, ENUM_TIMEFRAMES tf,
                                  datetime openBrokerTime, datetime closeBrokerTime, string phaseLabel)
{
   bool restoreAutoscroll = (chartId == ChartID());
   bool originalAutoscroll = (bool)ChartGetInteger(chartId, CHART_AUTOSCROLL);
   ChartSetInteger(chartId, CHART_AUTOSCROLL, false);
   ChartSetInteger(chartId, CHART_SHIFT, true);
   ChartSetDouble(chartId, CHART_SHIFT_SIZE, 15.0);
   long visibleBars = ChartGetInteger(chartId, CHART_VISIBLE_BARS);
   if(visibleBars <= 0) visibleBars = 100;
   int extraBackBars = (int)MathMax(5, MathRound((double)visibleBars * 0.20));
   int rightEdgeShift = 0;
   if(phaseLabel == "POST_EXIT" || openBrokerTime <= 0)
   {
      rightEdgeShift = 0;
   }
   else
   {
      int openBarIdx = (int)MathMax(0, iBarShift(symbol, tf, openBrokerTime, false));
      if(phaseLabel == "CLOSE" && closeBrokerTime > openBrokerTime)
      {
         int closeBarIdx = (int)MathMax(0, iBarShift(symbol, tf, closeBrokerTime, false));
         int rightPad = (int)MathMax(4, MathRound((double)visibleBars * 0.10));
         int tradeSpan = (int)MathMax(0, openBarIdx - closeBarIdx);
         if(tradeSpan + extraBackBars + rightPad >= visibleBars)
         {
            ChartSetInteger(chartId, CHART_SCALE, 2);
            ChartRedraw(chartId);
            visibleBars = ChartGetInteger(chartId, CHART_VISIBLE_BARS);
            if(visibleBars <= 0) visibleBars = 100;
            extraBackBars = (int)MathMax(5, MathRound((double)visibleBars * 0.20));
            rightPad = (int)MathMax(4, MathRound((double)visibleBars * 0.10));
         }
         rightEdgeShift = (int)MathMax(0, closeBarIdx - rightPad);
         rightEdgeShift = (int)MathMin(closeBarIdx, rightEdgeShift);
      }
      else
      {
         int normalAfter = (int)MathMax(5, MathRound((double)visibleBars * 0.30));
         rightEdgeShift = (int)MathMin(openBarIdx, MathMax(0, openBarIdx - normalAfter + extraBackBars));
      }
   }
   ChartNavigate(chartId, CHART_END, -rightEdgeShift);
   ChartRedraw(chartId);
   Sleep(150);
   if(restoreAutoscroll)
      ChartSetInteger(chartId, CHART_AUTOSCROLL, originalAutoscroll);
}

bool EP_WaitForScreenshotChart(long chartId, string symbol, ENUM_TIMEFRAMES tf, datetime anchorBrokerTime)
{
   SymbolSelect(symbol, true);
   datetime warmAnchor = (anchorBrokerTime > 0) ? anchorBrokerTime : TimeCurrent();
   for(int attempt = 0; attempt < 15; attempt++)
   {
      MqlRates warmRates[];
      CopyRates(symbol, tf, warmAnchor, 150, warmRates);
      ChartRedraw(chartId);
      int available = iBars(symbol, tf);
      if(available > 0 && (anchorBrokerTime <= 0 || iTime(symbol, tf, available - 1) <= anchorBrokerTime)) return true;
      Sleep(100);
   }
   Print("EdgePulse: Screenshot skipped; candles not ready for ", symbol, " ", EP_TimeframeToString(tf));
   return false;
}

//+------------------------------------------------------------------+
//| Draw TradingView-style Long/Short boxes, lines, arrows & card    |
//+------------------------------------------------------------------+
void EP_DrawTradingViewTradeOverlay(
   long chartId,
   string symbol,
   ENUM_TIMEFRAMES tf,
   string direction,
   datetime openBrokerTime,
   datetime closeBrokerTime,
   double entryPrice,
   double exitPrice,
   double sl,
   double tp,
   double volume,
   double netPnl,
   double pnlPct,
   double rrRealized,
   string phaseLabel
)
{
   if(chartId <= 0) return;
   string prefix = "EP_SHOT_";
   ObjectsDeleteAll(chartId, prefix);

   int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   if(digits <= 0) digits = 5;

   int periodSec = PeriodSeconds(tf);
   if(periodSec <= 0) periodSec = 900;

   datetime safeOpen = (openBrokerTime > 0) ? openBrokerTime : iTime(symbol, tf, MathMin(10, MathMax(0, Bars(symbol, tf) - 1)));
   datetime boxEndTime = (closeBrokerTime > safeOpen) ? closeBrokerTime : (safeOpen + (datetime)(periodSec * 10));
   bool isClosed = (closeBrokerTime > 0 && exitPrice > 0.0);

   // 1. Background Profit & Risk shaded zones (behind bright candles)
   if(tp > 0.0 && entryPrice > 0.0)
   {
      string tpBox = prefix + "TP_BOX";
      if(ObjectCreate(chartId, tpBox, OBJ_RECTANGLE, 0, safeOpen, entryPrice, boxEndTime, tp))
      {
         ObjectSetInteger(chartId, tpBox, OBJPROP_COLOR, C'14,56,46');
         ObjectSetInteger(chartId, tpBox, OBJPROP_FILL, true);
         ObjectSetInteger(chartId, tpBox, OBJPROP_BACK, true);
         ObjectSetInteger(chartId, tpBox, OBJPROP_WIDTH, 1);
         ObjectSetInteger(chartId, tpBox, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, tpBox, OBJPROP_HIDDEN, true);
      }
   }

   if(sl > 0.0 && entryPrice > 0.0)
   {
      string slBox = prefix + "SL_BOX";
      if(ObjectCreate(chartId, slBox, OBJ_RECTANGLE, 0, safeOpen, entryPrice, boxEndTime, sl))
      {
         ObjectSetInteger(chartId, slBox, OBJPROP_COLOR, C'66,22,34');
         ObjectSetInteger(chartId, slBox, OBJPROP_FILL, true);
         ObjectSetInteger(chartId, slBox, OBJPROP_BACK, true);
         ObjectSetInteger(chartId, slBox, OBJPROP_WIDTH, 1);
         ObjectSetInteger(chartId, slBox, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, slBox, OBJPROP_HIDDEN, true);
      }
   }

   // 2. Precision non-ray trendlines: Entry, SL, TP & Execution Path
   if(entryPrice > 0.0)
   {
      string entryLn = prefix + "ENTRY_LN";
      if(ObjectCreate(chartId, entryLn, OBJ_TREND, 0, safeOpen, entryPrice, boxEndTime, entryPrice))
      {
         EP_ShotSetNonRay(chartId, entryLn);
         ObjectSetInteger(chartId, entryLn, OBJPROP_COLOR, C'6,182,212');
         ObjectSetInteger(chartId, entryLn, OBJPROP_WIDTH, 2);
         ObjectSetInteger(chartId, entryLn, OBJPROP_STYLE, STYLE_SOLID);
         ObjectSetInteger(chartId, entryLn, OBJPROP_BACK, false);
         ObjectSetInteger(chartId, entryLn, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, entryLn, OBJPROP_HIDDEN, true);
      }
   }

   if(sl > 0.0)
   {
      string slLn = prefix + "SL_LN";
      if(ObjectCreate(chartId, slLn, OBJ_TREND, 0, safeOpen, sl, boxEndTime, sl))
      {
         EP_ShotSetNonRay(chartId, slLn);
         ObjectSetInteger(chartId, slLn, OBJPROP_COLOR, C'239,68,68');
         ObjectSetInteger(chartId, slLn, OBJPROP_WIDTH, 1);
         ObjectSetInteger(chartId, slLn, OBJPROP_STYLE, STYLE_DASH);
         ObjectSetInteger(chartId, slLn, OBJPROP_BACK, false);
         ObjectSetInteger(chartId, slLn, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, slLn, OBJPROP_HIDDEN, true);
      }
   }

   if(tp > 0.0)
   {
      string tpLn = prefix + "TP_LN";
      if(ObjectCreate(chartId, tpLn, OBJ_TREND, 0, safeOpen, tp, boxEndTime, tp))
      {
         EP_ShotSetNonRay(chartId, tpLn);
         ObjectSetInteger(chartId, tpLn, OBJPROP_COLOR, C'16,185,129');
         ObjectSetInteger(chartId, tpLn, OBJPROP_WIDTH, 1);
         ObjectSetInteger(chartId, tpLn, OBJPROP_STYLE, STYLE_DASH);
         ObjectSetInteger(chartId, tpLn, OBJPROP_BACK, false);
         ObjectSetInteger(chartId, tpLn, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, tpLn, OBJPROP_HIDDEN, true);
      }
   }

   if(isClosed && entryPrice > 0.0)
   {
      string pathLn = prefix + "EXEC_PATH";
      if(ObjectCreate(chartId, pathLn, OBJ_TREND, 0, safeOpen, entryPrice, closeBrokerTime, exitPrice))
      {
         EP_ShotSetNonRay(chartId, pathLn);
         ObjectSetInteger(chartId, pathLn, OBJPROP_COLOR, C'245,158,11');
         ObjectSetInteger(chartId, pathLn, OBJPROP_WIDTH, 2);
         ObjectSetInteger(chartId, pathLn, OBJPROP_STYLE, STYLE_DOT);
         ObjectSetInteger(chartId, pathLn, OBJPROP_BACK, false);
         ObjectSetInteger(chartId, pathLn, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, pathLn, OBJPROP_HIDDEN, true);
      }
   }

   // 3. Entry & Exit Arrows
   if(entryPrice > 0.0)
   {
      string entArr = prefix + "ENTRY_ARR";
      ENUM_OBJECT arrType = (direction == "BUY") ? OBJ_ARROW_BUY : OBJ_ARROW_SELL;
      if(ObjectCreate(chartId, entArr, arrType, 0, safeOpen, entryPrice))
      {
         ObjectSetInteger(chartId, entArr, OBJPROP_COLOR, (direction == "BUY") ? C'16,185,129' : C'239,68,68');
         ObjectSetInteger(chartId, entArr, OBJPROP_WIDTH, 2);
         ObjectSetInteger(chartId, entArr, OBJPROP_BACK, false);
         ObjectSetInteger(chartId, entArr, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, entArr, OBJPROP_HIDDEN, true);
      }
   }

   if(isClosed)
   {
      string exArr = prefix + "EXIT_ARR";
      if(ObjectCreate(chartId, exArr, OBJ_ARROW, 0, closeBrokerTime, exitPrice))
      {
         ObjectSetInteger(chartId, exArr, OBJPROP_ARROWCODE, 252);
         ObjectSetInteger(chartId, exArr, OBJPROP_COLOR, C'245,158,11');
         ObjectSetInteger(chartId, exArr, OBJPROP_WIDTH, 2);
         ObjectSetInteger(chartId, exArr, OBJPROP_BACK, false);
         ObjectSetInteger(chartId, exArr, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(chartId, exArr, OBJPROP_HIDDEN, true);
      }
   }

   // 4. Compact Top-Left Summary Card
   int cardH = isClosed ? 96 : 74;
   EP_ShotCreateRect(chartId, prefix + "CARD", 16, 16, 470, cardH, C'15,23,42', C'51,65,85');

   string slStr = (sl > 0.0) ? DoubleToString(sl, digits) : "-";
   string tpStr = (tp > 0.0) ? DoubleToString(tp, digits) : "-";
   string exStr = isClosed ? DoubleToString(exitPrice, digits) : "OPEN";
   string rStr  = isClosed ? StringFormat("%+.2fR", rrRealized) : "--";

   EP_ShotCreateLabel(
      chartId, prefix + "L1", 28, 24,
      StringFormat("EDGEPULSE AI  |  %s  %s  (%s)  |  %s", symbol, direction, EP_TimeframeToString(tf), phaseLabel),
      C'226,232,240', 10
   );
   EP_ShotCreateLabel(
      chartId, prefix + "L2", 28, 44,
      StringFormat("Lot: %.2f  |  Entry: %s  |  Exit: %s", volume, DoubleToString(entryPrice, digits), exStr),
      C'148,163,184', 9
   );
   EP_ShotCreateLabel(
      chartId, prefix + "L3", 28, 63,
      StringFormat("SL: %s  |  TP: %s  |  R: %s", slStr, tpStr, rStr),
      C'6,182,212', 9
   );
   if(isClosed)
   {
      color pnlClr = (netPnl >= 0.0) ? C'16,185,129' : C'239,68,68';
      string signPrefix = (netPnl >= 0.0) ? "+" : "-";
      EP_ShotCreateLabel(
         chartId, prefix + "L4", 28, 82,
         StringFormat("PnL: %s$%.2f (%+.2f%%)", signPrefix, MathAbs(netPnl), pnlPct),
         pnlClr, 9
      );
   }
}

//+------------------------------------------------------------------+
//| Capture a single clean annotated chart screenshot via temp chart |
//+------------------------------------------------------------------+
bool EP_CaptureAnnotatedShot(
   string baseUrl,
   string token,
   long ticket,
   string symbol,
   ENUM_TIMEFRAMES tf,
   string mediaType,
   string phaseLabel,
   string direction,
   datetime openBrokerTime,
   datetime closeBrokerTime,
   double entryPrice,
   double exitPrice,
   double sl,
   double tp,
   double volume,
   double netPnl,
   double pnlPct,
   double rrRealized,
   string templateName = ""
)
{
   FolderCreate(EP_TEMP_SNAP_DIR, 0);
   long bgChart = ChartOpen(symbol, tf);
   if(bgChart <= 0) return false;
   if(!EP_WaitForScreenshotChart(bgChart, symbol, tf, openBrokerTime))
   {
      ChartClose(bgChart);
      return false;
   }

   if(StringLen(templateName) > 0)
      ChartApplyTemplate(bgChart, templateName);
   else
      EP_ApplyCleanChartStyle(bgChart);

   EP_DrawTradingViewTradeOverlay(
      bgChart, symbol, tf, direction,
      openBrokerTime, closeBrokerTime,
      entryPrice, exitPrice, sl, tp, volume,
      netPnl, pnlPct, rrRealized, phaseLabel
   );
   EP_ShiftChartForTradeContext(bgChart, symbol, tf, openBrokerTime, closeBrokerTime, phaseLabel);

   datetime now = TimeGMT();
   string stamp = IntegerToString(ticket) + "_" + mediaType + "_" + IntegerToString((long)now);
   string localPath  = StringFormat("%s\\ep_%s.png", EP_TEMP_SNAP_DIR, stamp);
   string commonPath = StringFormat("%s\\ep_%s.png", EP_MEDIA_DIR, stamp);

   bool ok = false;
   if(ChartScreenShot(bgChart, localPath, 1440, 810, ALIGN_RIGHT))
   {
      if(EP_MoveLocalShotToCommon(localPath, commonPath))
         ok = EP_SendMultipartImage(baseUrl, token, ticket, mediaType, EP_TimeframeToString(tf), now, commonPath, true);
   }
   ChartClose(bgChart);
   return ok;
}

//+------------------------------------------------------------------+
//| Capture Entry/Close/Post-Exit & HTF shots strictly on bg charts  |
//+------------------------------------------------------------------+
void EP_CaptureAndUploadScreenshots(
   string baseUrl,
   string token,
   long ticket,
   string symbol,
   ENUM_TIMEFRAMES entryTf,
   ENUM_TIMEFRAMES htfTf,
   string phasePrefix,
   string direction = "BUY",
   datetime openBrokerTime = 0,
   datetime closeBrokerTime = 0,
   double entryPrice = 0.0,
   double exitPrice = 0.0,
   double sl = 0.0,
   double tp = 0.0,
   double volume = 0.0,
   double netPnl = 0.0,
   double pnlPct = 0.0,
   double rrRealized = 0.0,
   string templateName = ""
)
{
   ENUM_TIMEFRAMES resolvedTradeTf = EP_ResolveTradeScreenshotTF(entryTf);
   string entryMediaType = (phasePrefix == "EA_POST_EXIT") ? "EA_POST_EXIT" : (phasePrefix + "_ENTRY_TF");
   string phaseLabel = (phasePrefix == "EA_CLOSE") ? "CLOSE" : ((phasePrefix == "EA_POST_EXIT") ? "POST_EXIT" : "OPEN");

   EP_CaptureAnnotatedShot(
      baseUrl, token, ticket, symbol, resolvedTradeTf, entryMediaType, phaseLabel,
      direction, openBrokerTime, closeBrokerTime, entryPrice, exitPrice,
      sl, tp, volume, netPnl, pnlPct, rrRealized, templateName
   );

   if(phasePrefix == "EA_OPEN")
   {
      EP_CaptureAnnotatedShot(
         baseUrl, token, ticket, symbol, htfTf, "EA_OPEN_HTF", "OPEN HTF",
         direction, openBrokerTime, closeBrokerTime, entryPrice, exitPrice,
         sl, tp, volume, netPnl, pnlPct, rrRealized, templateName
      );
   }
}

//+------------------------------------------------------------------+
//| Save & Load tick-level MFE/MAE state in FILE_COMMON              |
//+------------------------------------------------------------------+
void EP_SaveTicketExcursions(long acctNum, const EP_TrackedTrade &trades[])
{
   FolderCreate(EP_STATE_DIR, FILE_COMMON);
   string path = StringFormat("%s\\state_%I64d.csv", EP_STATE_DIR, acctNum);
   int h = FileOpen(path, FILE_WRITE|FILE_TXT|FILE_COMMON, '\n', CP_UTF8);
   if(h == INVALID_HANDLE) return;
   for(int i = 0; i < ArraySize(trades); i++)
   {
      string line = StringFormat(
         "%I64d|%s|%s|%s|%.4f|%.8f|%.8f|%.8f|%.8f|%.8f|%.8f|%.8f|%I64d",
         trades[i].ticket, trades[i].symbol, trades[i].direction, trades[i].orderType,
         trades[i].volume, trades[i].entryPrice, trades[i].sl, trades[i].tp,
         trades[i].highWaterMark, trades[i].lowWaterMark,
         trades[i].maxFavDist, trades[i].maxAdvDist, (long)trades[i].openTime
      );
      FileWriteString(h, line + "\n");
   }
   FileClose(h);
}

void EP_LoadTicketExcursions(long acctNum, EP_TrackedTrade &trades[])
{
   ArrayResize(trades, 0);
   string path = StringFormat("%s\\state_%I64d.csv", EP_STATE_DIR, acctNum);
   int h = FileOpen(path, FILE_READ|FILE_TXT|FILE_COMMON, '\n', CP_UTF8);
   if(h == INVALID_HANDLE) return;
   while(!FileIsEnding(h))
   {
      string line = FileReadString(h);
      if(StringLen(line) < 5) continue;
      string parts[];
      int cnt = StringSplit(line, '|', parts);
      if(cnt < 13) continue;
      int idx = ArraySize(trades);
      ArrayResize(trades, idx + 1);
      trades[idx].ticket        = StringToInteger(parts[0]);
      trades[idx].symbol        = parts[1];
      trades[idx].direction     = parts[2];
      trades[idx].orderType     = parts[3];
      trades[idx].volume        = StringToDouble(parts[4]);
      trades[idx].entryPrice    = StringToDouble(parts[5]);
      trades[idx].sl            = StringToDouble(parts[6]);
      trades[idx].tp            = StringToDouble(parts[7]);
      trades[idx].highWaterMark = StringToDouble(parts[8]);
      trades[idx].lowWaterMark  = StringToDouble(parts[9]);
      trades[idx].maxFavDist    = StringToDouble(parts[10]);
      trades[idx].maxAdvDist    = StringToDouble(parts[11]);
      trades[idx].openTime      = (datetime)StringToInteger(parts[12]);
      trades[idx].seenThisCycle = false;
   }
   FileClose(h);
}

//+------------------------------------------------------------------+
//| Pixel-Responsive Dark-Mode On-Chart HUD                          |
//+------------------------------------------------------------------+
void EP_HudCreateRect(string name, int x, int y, int w, int h, color bg, color border)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, border);
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 10);
}

void EP_HudCreateLabel(string name, int x, int y, string text, color clr, int fontSize, string font = "Segoe UI")
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetString(0, name, OBJPROP_FONT, font);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 11);
}

void EP_HudCreateButton(string name, int x, int y, int w, int h, string text, color bg, color fg, int fontSize)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, fg);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetString(0, name, OBJPROP_FONT, "Segoe UI");
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 12);
}

void EP_DeleteHud()
{
   ObjectsDeleteAll(0, EP_HUD_PREFIX);
}

void EP_RenderHud(bool showHud, int scalePct, const EP_HudState &hud)
{
   if(!showHud)
   {
      EP_DeleteHud();
      return;
   }

   long chartW = ChartGetInteger(0, CHART_WIDTH_IN_PIXELS);
   long chartH = ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS);
   double baseScale = MathMax(0.75, MathMin(1.5, ((double)chartW / 1400.0))) * ((double)scalePct / 100.0);
   baseScale = MathMax(0.70, MathMin(1.80, baseScale));

   int panelW = (int)MathRound(285 * baseScale);
   int panelH = hud.minimized ? (int)MathRound(38 * baseScale) : (int)MathRound(196 * baseScale);
   if(chartW > 40 && panelW > chartW - 24) panelW = (int)(chartW - 24);
   if(chartH > 40 && panelH > chartH - 24) panelH = (int)(chartH - 24);

   int x0 = 14;
   int y0 = 24;
   int fontSm = MathMax(8, (int)MathRound(8.5 * baseScale));
   int fontMd = MathMax(9, (int)MathRound(9.5 * baseScale));

   color canvasClr = C'9,13,22';
   color cardClr   = C'17,24,39';
   color borderClr = hud.hardLocked ? C'239,68,68' : C'30,41,59';
   color emerald   = C'16,185,129';
   color crimson   = C'239,68,68';
   color amber     = C'245,158,11';
   color cyan      = C'6,182,212';
   color slateText = C'226,232,240';
   color mutedText = C'148,163,184';

   EP_HudCreateRect(EP_HUD_PREFIX + "BG", x0, y0, panelW, panelH, canvasClr, borderClr);
   EP_HudCreateLabel(EP_HUD_PREFIX + "DOT", x0 + (int)(10 * baseScale), y0 + (int)(9 * baseScale),
                     hud.connected ? "[ONLINE]" : "[OFFLINE]", hud.connected ? emerald : amber, fontSm);
   EP_HudCreateLabel(EP_HUD_PREFIX + "TITLE", x0 + (int)(74 * baseScale), y0 + (int)(8 * baseScale),
                     "EdgePulse AI", slateText, fontMd);
   EP_HudCreateButton(EP_HUD_PREFIX + "BTN_MIN", x0 + panelW - (int)(28 * baseScale), y0 + (int)(6 * baseScale),
                      (int)(22 * baseScale), (int)(22 * baseScale), hud.minimized ? "+" : "-", cardClr, slateText, fontSm);

   if(hud.minimized)
   {
      ObjectDelete(0, EP_HUD_PREFIX + "HP_LBL");
      ObjectDelete(0, EP_HUD_PREFIX + "HP_BG");
      ObjectDelete(0, EP_HUD_PREFIX + "HP_FILL");
      ObjectDelete(0, EP_HUD_PREFIX + "TILT");
      ObjectDelete(0, EP_HUD_PREFIX + "LOCK");
      ObjectDelete(0, EP_HUD_PREFIX + "QUEUE");
      ObjectDelete(0, EP_HUD_PREFIX + "BTN_IMP");
      ChartRedraw(0);
      return;
   }

   int rowY = y0 + (int)(38 * baseScale);
   int innerW = panelW - (int)(20 * baseScale);
   double hpClamped = MathMax(0.0, MathMin(100.0, hud.dailyHpPct));
   color hpClr = (hpClamped >= 60.0) ? emerald : ((hpClamped >= 30.0) ? amber : crimson);

   EP_HudCreateLabel(EP_HUD_PREFIX + "HP_LBL", x0 + (int)(10 * baseScale), rowY,
                     StringFormat("Daily Risk HP: %.1f%%", hpClamped), slateText, fontSm);
   EP_HudCreateRect(EP_HUD_PREFIX + "HP_BG", x0 + (int)(10 * baseScale), rowY + (int)(18 * baseScale),
                    innerW, (int)(10 * baseScale), cardClr, borderClr);
   int fillW = MathMax(2, (int)MathRound(innerW * (hpClamped / 100.0)));
   EP_HudCreateRect(EP_HUD_PREFIX + "HP_FILL", x0 + (int)(10 * baseScale), rowY + (int)(18 * baseScale),
                    fillW, (int)(10 * baseScale), hpClr, hpClr);

   rowY += (int)(36 * baseScale);
   color tiltClr = (hud.tiltScore >= 70) ? crimson : ((hud.tiltScore >= 35) ? amber : emerald);
   string tiltLevel = (hud.tiltScore >= 70) ? "HIGH RISK" : ((hud.tiltScore >= 35) ? "ELEVATED" : "CALM");
   EP_HudCreateLabel(EP_HUD_PREFIX + "TILT", x0 + (int)(10 * baseScale), rowY,
                     StringFormat("Tilt Meter: %d/100 (%s)", hud.tiltScore, tiltLevel), tiltClr, fontSm);

   rowY += (int)(22 * baseScale);
   EP_HudCreateLabel(EP_HUD_PREFIX + "LOCK", x0 + (int)(10 * baseScale), rowY,
                     hud.hardLocked ? "PROP GUARD: HARD LOCKED!" : "Prop Guard: Armed",
                     hud.hardLocked ? crimson : cyan, fontSm);

   rowY += (int)(22 * baseScale);
   EP_HudCreateLabel(EP_HUD_PREFIX + "QUEUE", x0 + (int)(10 * baseScale), rowY,
                     StringFormat("Offline Queue: %d | %s", hud.queuedCount, hud.statusText), mutedText, fontSm);

   rowY += (int)(26 * baseScale);
   EP_HudCreateButton(EP_HUD_PREFIX + "BTN_IMP", x0 + (int)(10 * baseScale), rowY,
                      innerW, (int)(26 * baseScale), "Sync Enriched History", cardClr, cyan, fontSm);

   ChartRedraw(0);
}

//+------------------------------------------------------------------+
//| Binary-search bar shift by broker timestamp (0=newest)           |
//+------------------------------------------------------------------+
int EP_FindBarShiftByTime(string symbol, ENUM_TIMEFRAMES tf, datetime targetBrokerTime)
{
   int avail = Bars(symbol, tf);
   if(avail <= 2 || targetBrokerTime <= 0) return -1;

   datetime oldest = iTime(symbol, tf, avail - 1);
   datetime newest = iTime(symbol, tf, 0);
   if(oldest <= 0 || targetBrokerTime < oldest - 86400) return -1;
   if(targetBrokerTime >= newest) return 0;

   int lo = 0;
   int hi = avail - 1;
   while(lo <= hi)
   {
      int mid = (lo + hi) / 2;
      datetime mt = iTime(symbol, tf, mid);
      if(mt == targetBrokerTime) return mid;
      if(mt > targetBrokerTime) lo = mid + 1;
      else hi = mid - 1;
   }
   if(lo >= avail) return avail - 1;
   return lo;
}

//+------------------------------------------------------------------+
//| Pure OHLC ATR(period) prior to startShift (MT4+MT5 compatible)   |
//+------------------------------------------------------------------+
double EP_CalcAtrFromHistory(string symbol, ENUM_TIMEFRAMES tf, int startShift, int period = 14)
{
   int avail = Bars(symbol, tf);
   if(startShift < 0 || period <= 0 || startShift + period + 1 >= avail) return 0.0;

   double trSum = 0.0;
   int used = 0;
   for(int k = startShift; k < startShift + period; k++)
   {
      double h = iHigh(symbol, tf, k);
      double l = iLow(symbol, tf, k);
      double prevC = iClose(symbol, tf, k + 1);
      if(h <= 0.0 || l <= 0.0 || prevC <= 0.0) continue;
      double tr = MathMax(h - l, MathMax(MathAbs(h - prevC), MathAbs(l - prevC)));
      trSum += tr;
      used++;
   }
   if(used <= 0) return 0.0;
   return trSum / (double)used;
}

//+------------------------------------------------------------------+
//| Build chronological OHLC slice array for [oldestShift..newest]   |
//+------------------------------------------------------------------+
string EP_BuildHistorySliceCandlesJson(string symbol, ENUM_TIMEFRAMES tf, int newestShift, int oldestShift, int digits)
{
   int avail = Bars(symbol, tf);
   if(avail <= 2 || oldestShift < newestShift) return "[]";

   int clampedOld = MathMin(avail - 1, oldestShift);
   int clampedNew = MathMax(1, newestShift);
   if(clampedOld < clampedNew) return "[]";

   string tfStr = EP_TimeframeToString(tf);
   string arr = "[";
   int added = 0;
   for(int sh = clampedOld; sh >= clampedNew; sh--)
   {
      datetime bt = iTime(symbol, tf, sh);
      if(bt <= 0) continue;
      double o = iOpen(symbol, tf, sh);
      double h = iHigh(symbol, tf, sh);
      double l = iLow(symbol, tf, sh);
      double c = iClose(symbol, tf, sh);
      long   v = (long)iVolume(symbol, tf, sh);
      string row = StringFormat(
         "{\"timeframe\":\"%s\",\"bar_time\":\"%s\",\"open\":%s,\"high\":%s,\"low\":%s,\"close\":%s,\"tick_volume\":%I64d}",
         tfStr,
         EP_TimeToIso8601(EP_BrokerTimeToUtc(bt)),
         DoubleToString(o, digits),
         DoubleToString(h, digits),
         DoubleToString(l, digits),
         DoubleToString(c, digits),
         v
      );
      if(added > 0) arr += ",";
      arr += row;
      added++;
   }
   arr += "]";
   return arr;
}

//+------------------------------------------------------------------+
//| Pick optimal OHLC timeframe by trade duration (fallback M15/H1)  |
//+------------------------------------------------------------------+
ENUM_TIMEFRAMES EP_OptimalHistoryTimeframe(string symbol, datetime openBrokerTime, datetime closeBrokerTime)
{
   long durSec = MathMax((long)0, (long)closeBrokerTime - (long)openBrokerTime);
   ENUM_TIMEFRAMES candidates[4];
   if(durSec <= 1800)
   {
      candidates[0] = PERIOD_M1;
      candidates[1] = PERIOD_M5;
      candidates[2] = PERIOD_M15;
      candidates[3] = PERIOD_H1;
   }
   else if(durSec <= 14400)
   {
      candidates[0] = PERIOD_M5;
      candidates[1] = PERIOD_M15;
      candidates[2] = PERIOD_H1;
      candidates[3] = PERIOD_M1;
   }
   else if(durSec <= 86400)
   {
      candidates[0] = PERIOD_M15;
      candidates[1] = PERIOD_H1;
      candidates[2] = PERIOD_M5;
      candidates[3] = PERIOD_H4;
   }
   else
   {
      candidates[0] = PERIOD_H1;
      candidates[1] = PERIOD_M15;
      candidates[2] = PERIOD_H4;
      candidates[3] = PERIOD_D1;
   }

   for(int i = 0; i < 4; i++)
   {
      ENUM_TIMEFRAMES tf = candidates[i];
      if(Bars(symbol, tf) < 5) continue;
      if(EP_FindBarShiftByTime(symbol, tf, openBrokerTime) >= 0 &&
         EP_FindBarShiftByTime(symbol, tf, closeBrokerTime) >= 0)
         return tf;
   }
   return PERIOD_H1;
}

//+------------------------------------------------------------------+
//| Build enriched JSON trade object with OHLC MFE/MAE, ATR & bars   |
//+------------------------------------------------------------------+
string EP_BuildEnrichedHistoryItemJson(
   long ticket,
   string symbol,
   string direction,
   datetime openBrokerTime,
   datetime closeBrokerTime,
   double volume,
   double entryPrice,
   double exitPrice,
   double sl,
   double tp,
   double commission,
   double swap,
   double grossPnl
)
{
   int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   if(digits <= 0) digits = 5;
   double netPnl = grossPnl + commission + swap;

   ENUM_TIMEFRAMES scanTf = EP_OptimalHistoryTimeframe(symbol, openBrokerTime, closeBrokerTime);
   int openShift  = EP_FindBarShiftByTime(symbol, scanTf, openBrokerTime);
   int closeShift = EP_FindBarShiftByTime(symbol, scanTf, closeBrokerTime);
   if(openShift < 0 || closeShift < 0)
   {
      scanTf     = PERIOD_M15;
      openShift  = EP_FindBarShiftByTime(symbol, scanTf, openBrokerTime);
      closeShift = EP_FindBarShiftByTime(symbol, scanTf, closeBrokerTime);
   }
   if(openShift < 0 || closeShift < 0)
   {
      scanTf     = PERIOD_H1;
      openShift  = EP_FindBarShiftByTime(symbol, scanTf, openBrokerTime);
      closeShift = EP_FindBarShiftByTime(symbol, scanTf, closeBrokerTime);
   }

   bool hasOhlc = false;
   double mfeDist = 0.0;
   double maeDist = 0.0;
   double mfePips = 0.0;
   double maePips = 0.0;
   double atrEntry = 0.0;
   string preBarsJson  = "[]";
   string inBarsJson   = "[]";
   string postBarsJson = "[]";

   if(openShift >= 0 && closeShift >= 0)
   {
      int avail = Bars(symbol, scanTf);
      int startSh = MathMin(avail - 1, MathMax(openShift, closeShift));
      int endSh   = MathMax(0, MathMin(openShift, closeShift));
      if(avail > 2 && startSh >= endSh)
      {
         hasOhlc = true;
         for(int sh = startSh; sh >= endSh; sh--)
         {
            double barHigh = iHigh(symbol, scanTf, sh);
            double barLow  = iLow(symbol, scanTf, sh);
            double fav = 0.0;
            double adv = 0.0;
            if(direction == "BUY")
            {
               fav = barHigh - entryPrice;
               adv = entryPrice - barLow;
            }
            else
            {
               fav = entryPrice - barLow;
               adv = barHigh - entryPrice;
            }
            if(fav > mfeDist) mfeDist = fav;
            if(adv > maeDist) maeDist = adv;
         }

         double pipSize = EP_GetPipSize(symbol);
         if(pipSize > 0.0)
         {
            mfePips = mfeDist / pipSize;
            maePips = maeDist / pipSize;
         }
         atrEntry = EP_CalcAtrFromHistory(symbol, scanTf, startSh + 1, 14);
         if(startSh + 1 < avail - 1)
         {
            preBarsJson = EP_BuildHistorySliceCandlesJson(
               symbol, scanTf, startSh + 1, MathMin(avail - 2, startSh + 50), digits
            );
         }
         inBarsJson = EP_BuildHistorySliceCandlesJson(
            symbol, scanTf, MathMax(1, endSh), MathMin(startSh, endSh + 119), digits
         );
         if(endSh >= 2)
         {
            postBarsJson = EP_BuildHistorySliceCandlesJson(
               symbol, scanTf, MathMax(1, endSh - 25), endSh - 1, digits
            );
         }
      }
   }

   string ohlcFields = StringFormat(",\"entry_tf\":\"%s\"", EP_TimeframeToString(scanTf));
   if(hasOhlc)
   {
      string atrPart = (atrEntry > 0.0) ? StringFormat(",\"atr_entry\":%s", DoubleToString(atrEntry, digits + 1)) : "";
      ohlcFields += StringFormat(
         ",\"data_source\":\"MT_HISTORY_ENRICHED\",\"mfe_precision\":\"BAR_OHLC\""
         ",\"mfe_pips\":%.2f,\"mae_pips\":%.2f"
         ",\"mfe_price_distance\":%s,\"mae_price_distance\":%s%s",
         mfePips, maePips,
         DoubleToString(mfeDist, digits + 1), DoubleToString(maeDist, digits + 1),
         atrPart
      )
      + ",\"pre_entry_bars\":" + preBarsJson
      + ",\"in_trade_bars\":" + inBarsJson
      + ",\"post_exit_bars\":" + postBarsJson;
   }
   else
   {
      ohlcFields += ",\"data_source\":\"MT_HISTORY_BASIC\",\"mfe_precision\":\"NONE\"";
   }

   string baseJson = StringFormat(
      "{\"broker_ticket\":%I64d,\"symbol\":\"%s\",\"direction\":\"%s\",\"order_type\":\"MARKET\","
      "\"open_time\":\"%s\",\"close_time\":\"%s\",\"volume_lots\":%.4f,"
      "\"actual_entry_price\":%s,\"exit_price\":%s,\"initial_sl\":%s,\"initial_tp\":%s,"
      "\"commission\":%.2f,\"swap\":%.2f,\"gross_pnl\":%.2f,\"net_pnl\":%.2f",
      ticket, EP_JsonEscape(symbol), EP_JsonEscape(direction),
      EP_TimeToIso8601(EP_BrokerTimeToUtc(openBrokerTime)),
      EP_TimeToIso8601(EP_BrokerTimeToUtc(closeBrokerTime)),
      MathMax(0.01, volume),
      DoubleToString(entryPrice, digits), DoubleToString(exitPrice, digits),
      DoubleToString(sl, digits), DoubleToString(tp, digits),
      commission, swap, grossPnl, netPnl
   );
   return baseJson + ohlcFields + "}";
}

#endif // __EDGEPULSE_COMMON_MQH__
