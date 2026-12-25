// Starts the program without its window. HEADLESS: a ready-made exe (the 32-bit build for Windows 7).
const {spawn}=require('child_process'),path=require('path'),exe=process.env.HEADLESS
module.exports=(env={})=>spawn(exe||'dotnet',exe?[]:[path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll')],{env:{...process.env,...env}})
