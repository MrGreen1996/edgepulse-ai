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
   string out = src;
   StringReplace(out, "\\", "\\\\");
   StringReplace(out, "\"", "\\\"");
   StringReplace(out, "\r", "\\r");
   StringReplace(out, "\n", "\\n");
   StringReplace(out, "\t", "\\t");
   return out;
}

//+------------------------------------------------------------------+
//| Convert ENUM_TIMEFRAMES to canonical string                      |
//+------------------------------------------------------------------+
string EP_TimeframeToString(ENUM_TIMEFRAMES tf)
{
   if(tf == PERIOD_CURRENT) tf = (ENUM_TIMEFRAMES)Period();
   switch(tf)
   {
      case PERIOD_M1:  return "M1";
      case PERIOD_M5:  return "M5";
      case PERIOD_M15: return "M15";
      case PERIOD_M30: return "M30";
      case PERIOD_H1:  return "H1";
      case PERIOD_H4:  return "H4";
      case PERIOD_D1:  return "D1";
      case PERIOD_W1:  return "W1";
      case PERIOD_MN1: return "MN1";
      default:         return "M15";
   }
}

ENUM_TIMEFRAMES EP_StringToTimeframe(string tfStr)
{
   string upper = tfStr;
   StringToUpper(upper);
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
   string fname = StringFormat("%s\\q_%I64d_%04d.epq", EP_QUEUE_DIR, (long)TimeGMT(), g_epQueueSeq % 10000);
   int h = FileOpen(fname, FILE_WRITE|FILE_TXT|FILE_COMMON, '\n', CP_UTF8);
   if(h == INVALID_HANDLE) return;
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
      int h = FileOpen(files[i], FILE_READ|FILE_TXT|FILE_COMMON, '\n', CP_UTF8);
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
//| Capture Entry TF (symbol-accurate) + non-flickering HTF shot     |
//+------------------------------------------------------------------+
void EP_CaptureAndUploadScreenshots(string baseUrl, string token, long ticket, string symbol, ENUM_TIMEFRAMES entryTf, ENUM_TIMEFRAMES htfTf, string phasePrefix)
{
   FolderCreate(EP_TEMP_SNAP_DIR, 0);
   datetime now = TimeGMT();
   string stamp = IntegerToString(ticket) + "_" + IntegerToString((long)now);

   string entryLocal  = StringFormat("%s\\%s_entry_%s.png", EP_TEMP_SNAP_DIR, phasePrefix, stamp);
   string entryCommon = StringFormat("%s\\%s_entry_%s.png", EP_MEDIA_DIR, phasePrefix, stamp);

   string entryMediaType = (phasePrefix == "EA_POST_EXIT") ? "EA_POST_EXIT" : (phasePrefix + "_ENTRY_TF");

   if(symbol == _Symbol)
   {
      if(ChartScreenShot(0, entryLocal, 1280, 720, ALIGN_RIGHT))
      {
         if(EP_MoveLocalShotToCommon(entryLocal, entryCommon))
            EP_SendMultipartImage(baseUrl, token, ticket, entryMediaType, EP_TimeframeToString(entryTf), now, entryCommon, true);
      }
   }
   else
   {
      long entryChart = ChartOpen(symbol, entryTf);
      if(entryChart > 0)
      {
         ChartSetInteger(entryChart, CHART_MODE, CHART_CANDLES);
         ChartSetInteger(entryChart, CHART_AUTOSCROLL, true);
         ChartRedraw(entryChart);
         if(ChartScreenShot(entryChart, entryLocal, 1280, 720, ALIGN_RIGHT))
         {
            if(EP_MoveLocalShotToCommon(entryLocal, entryCommon))
               EP_SendMultipartImage(baseUrl, token, ticket, entryMediaType, EP_TimeframeToString(entryTf), now, entryCommon, true);
         }
         ChartClose(entryChart);
      }
   }

   if(htfTf != entryTf && phasePrefix == "EA_OPEN")
   {
      long bgChart = ChartOpen(symbol, htfTf);
      if(bgChart > 0)
      {
         ChartSetInteger(bgChart, CHART_MODE, CHART_CANDLES);
         ChartSetInteger(bgChart, CHART_AUTOSCROLL, true);
         ChartRedraw(bgChart);
         string htfLocal  = StringFormat("%s\\%s_htf_%s.png", EP_TEMP_SNAP_DIR, phasePrefix, stamp);
         string htfCommon = StringFormat("%s\\%s_htf_%s.png", EP_MEDIA_DIR, phasePrefix, stamp);
         if(ChartScreenShot(bgChart, htfLocal, 1280, 720, ALIGN_RIGHT))
         {
            if(EP_MoveLocalShotToCommon(htfLocal, htfCommon))
               EP_SendMultipartImage(baseUrl, token, ticket, "EA_OPEN_HTF", EP_TimeframeToString(htfTf), now, htfCommon, true);
         }
         ChartClose(bgChart);
      }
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

   ENUM_TIMEFRAMES scanTf = PERIOD_M15;
   int openShift  = EP_FindBarShiftByTime(symbol, scanTf, openBrokerTime);
   int closeShift = EP_FindBarShiftByTime(symbol, scanTf, closeBrokerTime);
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
   string preBarsJson = "[]";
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
         if(endSh >= 2)
         {
            postBarsJson = EP_BuildHistorySliceCandlesJson(
               symbol, scanTf, MathMax(1, endSh - 20), endSh - 1, digits
            );
         }
      }
   }

   string ohlcFields = "";
   if(hasOhlc)
   {
      string atrPart = (atrEntry > 0.0) ? StringFormat(",\"atr_entry\":%s", DoubleToString(atrEntry, digits + 1)) : "";
      ohlcFields = StringFormat(
         ",\"data_source\":\"MT_HISTORY_ENRICHED\",\"mfe_precision\":\"BAR_OHLC\""
         ",\"mfe_pips\":%.2f,\"mae_pips\":%.2f"
         ",\"mfe_price_distance\":%s,\"mae_price_distance\":%s%s"
         ",\"pre_entry_bars\":%s,\"post_exit_bars\":%s",
         mfePips, maePips,
         DoubleToString(mfeDist, digits + 1), DoubleToString(maeDist, digits + 1),
         atrPart, preBarsJson, postBarsJson
      );
   }
   else
   {
      ohlcFields = ",\"data_source\":\"MT_HISTORY_BASIC\",\"mfe_precision\":\"NONE\"";
   }

   return StringFormat(
      "{\"broker_ticket\":%I64d,\"symbol\":\"%s\",\"direction\":\"%s\",\"order_type\":\"MARKET\","
      "\"open_time\":\"%s\",\"close_time\":\"%s\",\"volume_lots\":%.4f,"
      "\"actual_entry_price\":%s,\"exit_price\":%s,\"initial_sl\":%s,\"initial_tp\":%s,"
      "\"commission\":%.2f,\"swap\":%.2f,\"gross_pnl\":%.2f,\"net_pnl\":%.2f%s}",
      ticket, EP_JsonEscape(symbol), EP_JsonEscape(direction),
      EP_TimeToIso8601(EP_BrokerTimeToUtc(openBrokerTime)),
      EP_TimeToIso8601(EP_BrokerTimeToUtc(closeBrokerTime)),
      MathMax(0.01, volume),
      DoubleToString(entryPrice, digits), DoubleToString(exitPrice, digits),
      DoubleToString(sl, digits), DoubleToString(tp, digits),
      commission, swap, grossPnl, netPnl, ohlcFields
   );
}

#endif // __EDGEPULSE_COMMON_MQH__
