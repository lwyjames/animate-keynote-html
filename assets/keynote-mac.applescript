-- Keynote presentation.  Run using the included Build.command.
-- This file is plain UTF-8 AppleScript. Only Keynote receives Apple events.
-- Positions use Keynote points. Negative coordinates are intentional.
-- Shot = {start ms, hold ms, transition ms, label, notes, artwork list, effect, live cue}
-- Each artwork entry = {file, x, y, width, height, opacity percent}.
on nativeScore()
__TABLE__
end nativeScore

on preferredIndex(knNames, knOptions)
    repeat with knCandidate in knOptions
        repeat with knJ from 1 to (count of knNames)
            if (item knJ of knNames) is (contents of knCandidate) then return knJ
        end repeat
    end repeat
    return 0
end preferredIndex

on freshDocument()
    tell application "Keynote"
        activate
        if playing is true then error "请先退出当前放映。"
        log ("Keynote " & (version as text))
        set knNames to name of every theme
        set knIx to my preferredIndex(knNames, {"Basic Black", "基本黑色", "黑色", "Black", "純黑色", "Basic White", "基本白色", "White", "白色"})
        if knIx is 0 then set knIx to 1
        set knTheme to theme knIx
        set knDoc to make new document with properties {document theme:knTheme, width:__WIDTH__, height:__HEIGHT__}
        if (width of knDoc) is not __WIDTH__ then set width of knDoc to __WIDTH__
        if (height of knDoc) is not __HEIGHT__ then set height of knDoc to __HEIGHT__
        if (width of knDoc is not __WIDTH__) or (height of knDoc is not __HEIGHT__) then error "无法创建 __WIDTH__ × __HEIGHT__ 画布。"
        set knLayouts to name of every slide layout of knDoc
        set knBlank to my preferredIndex(knLayouts, {"Blank", "空白", "空白幻灯片", "空白投影片", "空白幻燈片", "Leer", "Vide", "En blanco", "Vuota", "白紙", "빈 화면"})
        if knBlank is not 0 then
            set base layout of slide 1 of knDoc to slide layout knBlank of knDoc
        else
            log "未找到本地化空白布局，使用无标题的第一页和独立纯色底图。"
        end if
        try
            set title showing of slide 1 of knDoc to false
        end try
        try
            set body showing of slide 1 of knDoc to false
        end try
        if (count of slides of knDoc) is not 1 then error "新建文稿中的初始页数异常。"
        if (count of images of slide 1 of knDoc) is not 0 then error "初始布局含图片。请使用基本黑色主题的空白布局。"
        return knDoc
    end tell
end freshDocument

on findRow(knKey, knRows)
    repeat with knR in knRows
        if (item 1 of knR) is knKey then return (contents of knR)
    end repeat
    return missing value
end findRow

on layerKey(knPic)
    tell application "Keynote"
        try
            set knLabel to description of knPic
            if knLabel is not missing value then
                if knLabel starts with "Layer:/" then return text 8 thru -1 of knLabel
            end if
        end try
        return (file name of knPic) as text
    end tell
end layerKey

on placeLayer(knPic, knRow)
    set {knKey, knX, knY, knW, knH, knAlpha} to knRow
    tell application "Keynote"
        if (width of knPic) is not knW then set width of knPic to knW
        set knDelta to (height of knPic) - knH
        if knDelta > 1 or knDelta < -1 then set height of knPic to knH
        set position of knPic to {knX, knY}
        if (opacity of knPic) is not knAlpha then set opacity of knPic to knAlpha
    end tell
end placeLayer

on addLayer(knPage, knRoot, knRow)
    set {knKey, knX, knY, knW, knH, knAlpha} to knRow
    set knFile to (POSIX file (knRoot & "/" & knKey)) as alias
    tell application "Keynote"
        tell knPage
            set knPic to make new image with properties {file:knFile, width:knW, height:knH, position:{knX, knY}}
        end tell
        try
            set description of knPic to ("Layer:/" & knKey)
        end try
        my placeLayer(knPic, knRow)
    end tell
end addLayer

on applyShot(knPage, knRoot, knRows, knBefore)
    -- Work only on the new slide. Keep identities from the duplicate for Magic Move.
    set knFound to {}
    tell application "Keynote"
        set knPrior to count of images of knPage
        if knPrior is not (count of knBefore) then error "复制后的图层数不匹配。"
        if knPrior > 0 then
            repeat with knJ from knPrior to 1 by -1
                set knPic to image knJ of knPage
                set knKey to my layerKey(knPic)
                if knKey is in knFound then error ("重复图层 " & knKey)
                if (my findRow(knKey, knBefore)) is missing value then error ("未知的图层 " & knKey)
                set knRow to my findRow(knKey, knRows)
                if knRow is missing value then
                    -- Remove only our own outgoing layers on this newly duplicated slide.
                    delete knPic
                else
                    my placeLayer(knPic, knRow)
                    set end of knFound to knKey
                end if
            end repeat
        end if
    end tell
    repeat with knR in knRows
        set knItem to contents of knR
        set knKey to item 1 of knItem
        if knKey is not in knFound then my addLayer(knPage, knRoot, knItem)
    end repeat
end applyShot

on configureCue(knPage, knN, knCount, knLive, knShot)
    set {knAt, knWait, knDur, knHeading, knSpoken, knRows, knFx, knCue} to knShot
    set knAuto to true
    if knLive and ((item 8 of knShot) is not "") then
        set knAuto to false
        set knWait to 0
    end if
    set knSeconds to knDur / 1000
    set knDelay to knWait / 1000
    set knNote to knSpoken
    if (knAuto is false) and (knN < knCount) then
        set knNote to knNote & return & "〔点按〕" & knCue
    end if
    tell application "Keynote"
        try
            set presenter notes of knPage to knNote
        on error
            log ("WARN 无法写入第 " & knN & " 页演讲者备注。")
        end try
        if knN = knCount then
            set transition properties of knPage to {transition effect:no transition effect, automatic transition:false, transition delay:0.0}
        else if knFx is "magic" then
            set transition properties of knPage to {transition effect:magic move, transition duration:knSeconds, transition delay:knDelay, automatic transition:knAuto}
        else
            set transition properties of knPage to {transition effect:dissolve, transition duration:knSeconds, transition delay:knDelay, automatic transition:knAuto}
        end if
    end tell
end configureCue

on inspectShot(knPage, knN, knCount, knLive, knShot)
    set knRows to item 6 of knShot
    set knSeen to {}
    set knWarnings to 0
    tell application "Keynote"
        set knObjects to count of images of knPage
        if knObjects is not (count of knRows) then error ("第 " & knN & " 页图层数量不符。")
        repeat with knJ from 1 to knObjects
            set knPic to image knJ of knPage
            set knId to my layerKey(knPic)
            if knId is in knSeen then error ("重复图层 " & knId)
            set end of knSeen to knId
            set knCheck to my findRow(knId, knRows)
            if knCheck is missing value then error ("未找到图层 " & knId)
            set {knPX, knPY} to position of knPic
            set knActual to {knPX, knPY, (width of knPic), (height of knPic), (opacity of knPic)}
            repeat with knQ from 1 to 5
                set knDelta to (item knQ of knActual) - (item (knQ + 1) of knCheck)
                if knDelta > 1 or knDelta < -1 then
                    set knWarnings to knWarnings + 1
                    log ("WARN page " & knN & " " & knId & " field " & knQ & " expected " & (item (knQ + 1) of knCheck) & " got " & (item knQ of knActual))
                end if
            end repeat
        end repeat
        set knProps to transition properties of knPage
        set knEffect to transition effect of knProps
        set knIsAuto to automatic transition of knProps
        if knN = knCount then
            if knIsAuto is true then error "最后一页仍会自动前进。"
            if knEffect is not (no transition effect) then error "最后一页仍有转场。"
        else
            if (item 7 of knShot) is "magic" then
                if knEffect is not magic move then error ("第 " & knN & " 页未保存神奇移动。")
            else
                if knEffect is not dissolve then error ("第 " & knN & " 页未保存叠化。")
            end if
            set knExpectedAuto to true
            if knLive and ((item 8 of knShot) is not "") then set knExpectedAuto to false
            if knIsAuto is not knExpectedAuto then error ("第 " & knN & " 页触发方式不匹配。")
            set knDiff to ((transition duration of knProps) * 1000) - (item 3 of knShot)
            if knDiff > 55 or knDiff < -55 then
                log ("WARN duration on slide " & knN & " differs by " & knDiff & " ms")
                set knWarnings to knWarnings + 1
            end if
            if knExpectedAuto then
                set knDiff to ((transition delay of knProps) * 1000) - (item 2 of knShot)
                if knDiff > 55 or knDiff < -55 then
                    log ("WARN delay on slide " & knN & " differs by " & knDiff & " ms")
                    set knWarnings to knWarnings + 1
                end if
            end if
        end if
        log ("Checked page " & knN & " | " & knObjects & " layers")
    end tell
    return knWarnings
end inspectShot

on run knArgs
    if (count of knArgs) is not 4 then error "请通过 Build.command 运行。"
    set {knRoot, knPath, knMode, knScope} to knArgs
    set knOutput to POSIX file knPath
    set knShots to my nativeScore()
    if knMode = "Check" then
        tell application "Keynote"
            set knVersion to version as text
            set knThemeCount to count of themes
        end tell
        return ("OK  Keynote " & knVersion & " | " & knThemeCount & " themes | __FILES__ PNG")
    end if
    set knLive to (knMode = "Live")
    set knCount to knScope as integer
    if (knCount < 1) or (knCount > (count of knShots)) then error "页数超出范围。"
    set knPhase to "创建 __WIDTH__ × __HEIGHT__ 文稿"
    set knWarnings to 0
    try
        with timeout of 900 seconds
            set knDoc to my freshDocument()
            set knBefore to {}
            repeat with knN from 1 to knCount
                set knShot to item knN of knShots
                set knPhase to ("第 " & knN & " 页 " & (item 4 of knShot))
                log knPhase
                tell application "Keynote"
                    if ((count of slides of knDoc) is not (knN - 1)) and (knN > 1) then error "文稿页数发生变化，请稍后重新生成。"
                    if knN > 1 then
                        tell knDoc to duplicate last slide to end of slides
                    end if
                    if (count of slides of knDoc) is not knN then error "复制页面失败。"
                    set knPage to slide knN of knDoc
                end tell
                my applyShot(knPage, knRoot, (item 6 of knShot), knBefore)
                set knBefore to item 6 of knShot
            end repeat
            repeat with knN from 1 to knCount
                set knPhase to ("设置第 " & knN & " 页转场")
                tell application "Keynote" to set knPage to slide knN of knDoc
                my configureCue(knPage, knN, knCount, knLive, (item knN of knShots))
            end repeat
            set knPhase to "保存 Keynote 文稿"
            tell application "Keynote"
                try
                    set current slide of knDoc to slide 1 of knDoc
                end try
                save knDoc in knOutput
                if (width of knDoc is not __WIDTH__) or (height of knDoc is not __HEIGHT__) then error "页面尺寸异常。"
                if (count of slides of knDoc) is not knCount then error "页数异常。"
            end tell
            repeat with knN from 1 to knCount
                set knPhase to ("核对第 " & knN & " 页")
                tell application "Keynote" to set knPage to slide knN of knDoc
                set knWarnings to knWarnings + (my inspectShot(knPage, knN, knCount, knLive, (item knN of knShots)))
            end repeat
        end timeout
    on error knMessage number knErr
        error (knPhase & " — " & knMessage) number knErr
    end try
    if knWarnings > 0 then return ("WARN 请核对 " & knWarnings & " 项数值偏差，详见 Build.log。")
    return ("OK __WIDTH__ × __HEIGHT__ / " & knCount & " slides / " & knMode)
end run
