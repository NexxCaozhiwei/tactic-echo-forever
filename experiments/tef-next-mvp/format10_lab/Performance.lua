-- 复用现有采集帧统计性能；默认关闭，仅在用户显式开启后采样。
local _,lab=...
local P={active=false,mode="未知",metrics={},counters={},sampleLimit=512}; lab.Performance=P
local function finite(value)
 return type(value)=="number" and value==value and value~=math.huge and value~=-math.huge
end
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil end
 return value
end
function P.setMode(mode) P.mode=mode end
function P.start()
 if type(debugprofilestop)~="function" then return false,"客户端没有 debugprofilestop" end
 P.metrics={}; P.counters={}; P.startedAt=type(GetTime)=="function" and GetTime() or nil
 P.startedClock=debugprofilestop(); P.active=true
 return true
end
function P.record(name,value)
 if not P.active or type(name)~="string" or not finite(value) or value<0 then return end
 local metric=P.metrics[name]
 if not metric then metric={count=0,total=0,min=nil,max=0,samples={},next=0}; P.metrics[name]=metric end
 metric.count=metric.count+1; metric.total=metric.total+value
 metric.min=metric.min and math.min(metric.min,value) or value; metric.max=math.max(metric.max,value)
 metric.next=metric.next%P.sampleLimit+1; metric.samples[metric.next]=value
end
function P.count(name,amount)
 if not P.active or type(name)~="string" then return end
 if not finite(amount) then amount=1 end
 P.counters[name]=(P.counters[name] or 0)+amount
end
function P.measure(name,fn,...)
 if not P.active or type(debugprofilestop)~="function" then return fn(...) end
 local started=debugprofilestop()
 local a,b,c,d,e=fn(...)
 P.record(name,debugprofilestop()-started)
 return a,b,c,d,e
end
function P.frameStart()
 if P.active and type(debugprofilestop)=="function" then return debugprofilestop() end
end
function P.frameEnd(started,changed)
 if not P.active or not started then return end
 P.record("采集帧总耗时",debugprofilestop()-started)
 if finite(changed) then P.record("每帧变更绘制格数",changed) end
 P.count("完整采集帧",1)
end
function P.snapshot()
 local metrics={}
 for name,item in pairs(P.metrics) do
  local samples={}
  for _,value in pairs(item.samples) do samples[#samples+1]=value end
  table.sort(samples)
  local p95=#samples>0 and samples[math.max(1,math.ceil(#samples*0.95))] or nil
  metrics[name]={count=item.count,average=item.count>0 and item.total/item.count or 0,
   minimum=item.min or 0,maximum=item.max,p95=p95,sampleCount=#samples}
 end
 local version,build
 if type(GetBuildInfo)=="function" then
  local ok,v,b=pcall(GetBuildInfo); if ok then version=public(v,"string"); build=public(b,"string") end
 end
 local elapsed
 if P.startedAt and type(GetTime)=="function" then
  local ok,value=pcall(GetTime); if ok and finite(value) then elapsed=math.max(0,value-P.startedAt) end
 end
 local counters={}; for name,value in pairs(P.counters) do counters[name]=value end
 local frameMetric=P.metrics["采集帧总耗时"]
 local measuredCpu=frameMetric and frameMetric.total or nil
 local cpuPercent=measuredCpu and elapsed and elapsed>0 and measuredCpu/(elapsed*10) or nil
 local memoryKB
 if type(collectgarbage)=="function" then
  local ok,value=pcall(collectgarbage,"count")
  if ok then memoryKB=public(value,"number"); if memoryKB and not finite(memoryKB) then memoryKB=nil end end
 end
 return {schemaVersion=1,source="PUBLIC_READONLY_PROBE",product="wowf",version=version,build=build,
  mode=P.mode,elapsedSeconds=elapsed,metrics=metrics,counters=counters,
  measuredCpuMilliseconds=measuredCpu,measuredCpuPercentSingleCore=cpuPercent,memoryKB=memoryKB}
end
function P.stop()
 P.active=false
 local result=P.snapshot()
 if type(TEF10DB)=="table" and type(issecretvalue)=="function" then
  local ok,secret=pcall(issecretvalue,TEF10DB)
  if ok and secret==false then pcall(function() TEF10DB.performanceSnapshot=result end) end
 end
 return result
end
local function summary(value)
 local elapsed=value.elapsedSeconds and string.format("%.1f 秒",value.elapsedSeconds) or "时间未知"
 return "客户端 "..tostring(value.product).."/"..tostring(value.build).." · 来源 "..tostring(value.mode).." · 时长 "..elapsed
end
function P.command(action)
 if action=="start" then
  local ok,reason=P.start()
  print(ok and "TEF 性能采样已启动；仅统计只读采集，不包含截图端。" or ("TEF 性能采样未启动："..tostring(reason)))
 elseif action=="stop" then
  local value=P.stop(); print("TEF 性能采样已停止并保存："..summary(value))
  local names={}; for name in pairs(value.metrics) do names[#names+1]=name end; table.sort(names)
  for _,name in ipairs(names) do local metric=value.metrics[name]
   print(string.format("%s：样本 %d，平均 %.3f 毫秒，P95 %.3f 毫秒，最大 %.3f 毫秒",name,metric.count,metric.average,metric.p95 or 0,metric.maximum))
  end
  for name,count in pairs(value.counters) do print(name.."："..tostring(count)) end
 elseif action=="status" then
  print("TEF 性能采样"..(P.active and "运行中" or "已停止").."："..summary(P.snapshot()))
 else print("格式：/tef10probe perf start | stop | status") end
end
