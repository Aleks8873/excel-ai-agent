' ============================================================
' НАСТРОЙКИ (добавить в начало модуля)
' ============================================================
Private Const PQ_TABLES As String = "Table1,Table2,Table3,Table4,Table5,Table6"
Private Const SHEET_BLOCK As String = "Block"
Private Const MTRX_FOLDER As String = "\\SERVER\SHARE\FOLDER\"
' ============================================================

Sub КвотыPQ()
    Dim putt As String
    Dim putt2 As String
    Dim shbl As String
    Dim исходнаяКнига As Workbook
    Dim badList As String

    Set исходнаяКнига = ActiveWorkbook
    shbl = ActiveWorkbook.Name
    putt = исходнаяКнига.Worksheets("Инфо").Range("M1").Value
    putt2 = исходнаяКнига.Worksheets("Инфо").Range("M2").Value

    Application.DisplayAlerts = False

    ' --- Обновляем Power Query
    Call RefreshOnlyConnection

    ' --- Проверяем обновление
    badList = ПроверкаОбновления()

    If Len(badList) > 0 Then
        Call ЗаблокироватьОтчет(badList)
        Err.Raise vbObjectError + 513, "КвотыPQ", _
            "Не все подключения/таблицы обновились:" & vbCrLf & vbCrLf & _
            badList & vbCrLf & _
            "Отчёт не сформирован."
        Exit Sub
    End If

    ' --- Всё ок — формируем отчёты
    Call ОбновлениеОтдельногоЗапроса
    Call Datykub
    Call Clear_and_AutoImport
    Call Сохр
    Call Формирование_отчета_квоты
    Call Копирка
    Sheets(Array("Свод")).Select
    Call СохрКак(putt)
    Call Закр
    Call Формирование_отчета_квоты_расхождения
    Call Копирка
    Call СохрКак(putt2)
    Call Закр
    Call Закр(shbl)
End Sub

Sub RefreshOnlyConnection()
    Dim conn As WorkbookConnection
    For Each conn In ActiveWorkbook.Connections
        conn.Refresh
    Next conn
End Sub

Sub ОбновлениеPowerQuery()
    ThisWorkbook.RefreshAll
End Sub

Sub ОбновлениеОтдельногоЗапроса()
    Application.CalculateFullRebuild
    ThisWorkbook.Worksheets("Discrepancies_source").ListObjects("Discrepancies_table").QueryTable.Refresh
End Sub

Function ПроверкаОбновления() As String
    Dim bad As String
    Dim ws As Worksheet
    Dim lo As ListObject
    Dim loCol As ListColumn
    Dim lastRefresh As Variant
    Dim tblNames() As String
    Dim i As Long
    Dim found As Boolean
    Dim mtrxPath As String
    Dim fso As Object, f As Object

    bad = ""

    ' --- 1. Проверка таблиц Power Query по служебному столбцу
    tblNames = Split(PQ_TABLES, ",")

    For i = LBound(tblNames) To UBound(tblNames)
        Dim tName As String
        tName = Trim(tblNames(i))
        found = False

        For Each ws In ThisWorkbook.Worksheets
            For Each lo In ws.ListObjects
                If lo.Name = tName Then
                    found = True
                    Set loCol = Nothing
                    On Error Resume Next
                    Set loCol = lo.ListColumns("Query Last Updated")
                    On Error GoTo 0

                    If loCol Is Nothing Then
                        bad = bad & "• Таблица '" & tName & "' — нет столбца 'Query Last Updated'" & vbCrLf
                    ElseIf lo.DataBodyRange Is Nothing Then
                        bad = bad & "• Таблица '" & tName & "' — пустая" & vbCrLf
                    Else
                        lastRefresh = lo.DataBodyRange.Cells(1, loCol.Index).Value

                        If IsEmpty(lastRefresh) Or lastRefresh = "" Then
                            bad = bad & "• Таблица '" & tName & "' — метка пустая" & vbCrLf
                        ElseIf IsDate(lastRefresh) Then
                            If Format(lastRefresh, "yyyy-mm-dd") <> Format(Date, "yyyy-mm-dd") Then
                                bad = bad & "• Таблица '" & tName & "' — обновлена " & _
                                      Format(lastRefresh, "DD.MM.YYYY HH:NN") & vbCrLf
                            End If
                        ElseIf IsNumeric(lastRefresh) Then
                            Dim dt As Date
                            dt = CDate(CDbl(lastRefresh))
                            If Format(dt, "yyyy-mm-dd") <> Format(Date, "yyyy-mm-dd") Then
                                bad = bad & "• Таблица '" & tName & "' — обновлена " & _
                                      Format(dt, "DD.MM.YYYY HH:NN") & vbCrLf
                            End If
                        Else
                            bad = bad & "• Таблица '" & tName & "' — метка не распознана: '" & _
                                  CStr(lastRefresh) & "'" & vbCrLf
                        End If
                    End If
                    Exit For
                End If
            Next lo
            If found Then Exit For
        Next ws

        If Not found Then
            bad = bad & "• Таблица '" & tName & "' — не найдена в книге" & vbCrLf
        End If
    Next i

    ' --- 2. Проверка файла матрицы
    mtrxPath = MTRX_FOLDER & "Matrix_" & _
               Format(Date - 1, "dd-mm-yyyy") & ".xlsx"

    Set fso = CreateObject("Scripting.FileSystemObject")
    If Not fso.FileExists(mtrxPath) Then
        bad = bad & "• Файл матрицы не найден: " & mtrxPath & vbCrLf
    Else
        Set f = fso.GetFile(mtrxPath)
        If f.Size < 1000 Then
            bad = bad & "• Файл матрицы подозрительно мал (" & f.Size & " байт)" & vbCrLf
        End If
    End If

    ПроверкаОбновления = bad
End Function

Sub ЗаблокироватьОтчет(reason As String)
    Dim ws As Worksheet

    Set ws = ThisWorkbook.Sheets("Block")

    Application.DisplayAlerts = False
    ws.Visible = xlSheetVisible
    ws.Cells.Clear

    With ws.Range("A1")
        .Value = "ОТЧЁТ НЕ СФОРМИРОВАН"
        .Font.Size = 20
        .Font.Bold = True
        .Font.Color = RGB(192, 0, 0)
    End With

    ws.Range("A3").Value = "Причина: не все подключения/таблицы обновились"
    ws.Range("A4").Value = "Время: " & Format(Now, "DD.MM.YYYY HH:NN")
    ws.Range("A6").Value = reason
    ws.Range("A6").WrapText = True
    ws.Columns("A").ColumnWidth = 120

    Application.DisplayAlerts = True
End Sub

Sub Clear_and_AutoImport()
    Dim ws As Worksheet
    Dim sourceSheet As Worksheet
    Dim destSheet As Worksheet
    Dim lastRowSource As Long

    Application.ScreenUpdating = False
    Application.Calculation = xlCalculationManual
    Application.EnableEvents = False
    Application.DisplayAlerts = False

    For Each ws In ThisWorkbook.Worksheets
        If ws.Visible = xlSheetVisible Then

            Select Case Trim(ws.Name)

                Case "Details_SKU"
                    Set destSheet = ws
                    Set sourceSheet = ThisWorkbook.Worksheets("Details_SKU_source")
                    lastRowSource = sourceSheet.Cells(sourceSheet.Rows.Count, "A").End(xlUp).Row

                    If lastRowSource > 1 Then
                        destSheet.Cells.ClearContents
                        With sourceSheet
                            .Range("B1:S" & lastRowSource).Copy
                            destSheet.Range("A1").PasteSpecial Paste:=xlPasteValues
                        End With
                    End If

                Case "Discrepancies"
                    Set destSheet = ws
                    Set sourceSheet = ThisWorkbook.Worksheets("Discrepancies_source")
                    lastRowSource = sourceSheet.Cells(sourceSheet.Rows.Count, "A").End(xlUp).Row

                    If lastRowSource > 1 Then
                        destSheet.Cells.ClearContents
                        With sourceSheet
                            .Range("A1:J" & lastRowSource).Copy
                            destSheet.Range("A1").PasteSpecial Paste:=xlPasteValues
                        End With
                    End If

                    Application.CutCopyMode = False

            End Select
        End If
    Next ws

    Application.CutCopyMode = False
    Application.Calculation = xlCalculationAutomatic
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
End Sub

Function Stroka(inum, Optional listi = "Нет")
    If listi = "Нет" Then listi = ThisWorkbook.ActiveSheet.Name
    If inum > 0 Then
        Stroka = ThisWorkbook.Sheets(listi).Cells(1000000, inum).End(xlUp).Row
    Else
        inum = -inum
        Stroka = ThisWorkbook.Sheets(listi).Cells(1, inum).End(xlDown).Row
        If ThisWorkbook.Sheets(listi).Cells(1, inum).Value = "" And ThisWorkbook.Sheets(listi).Cells(2, inum).Value = "" Then Stroka = 1
    End If
End Function

Sub Datykub(Optional dat = "Нет", Optional ByVal lisi = "Инфо", Optional ByVal svo = "A1", Optional ByVal da = "E1", Optional ByVal ma = "H1")
    Set info = ThisWorkbook.Worksheets(lisi)
    ss10 = Range(svo).Column: ss1 = Stroka(-ss10, info.Name)
    ss20 = Range(da).Column: ss2 = Stroka(-ss20, info.Name)
    ss30 = Range(ma).Column: ss3 = Stroka(-ss30, info.Name)

    If Not (dat = "Нет") Then info.Cells(1, ss20 + 1).Value = dat
    Dim dats()

    For i = 2 To ss1
        ReDim dats(1 To 1)
        m1 = info.Cells(i, ss10 + 2).Value
        d1 = ""
        For t = 2 To ss3
            If m1 = info.Cells(t, ss30).Value Then
                d1 = info.Cells(t, ss30 + 1).Value
                GoTo uuty
            End If
        Next t
uuty:
        ad = d1: ddi = "": l = 0
узерь:
        If Len(ad) < 4 Then GoTo завершение
        a1 = InStr(ad, " / "): a2 = InStr(ad, " - ")
        dd1 = "": dd2 = ""
        If a1 = 0 And a2 = 0 Then
            dd1 = DateValue(ad): dd2 = dd1: ad = ""
        Else
            If a1 > 0 Then
                ddi = Left(ad, a1 - 1)
                ad = Mid(ad, a1 + 3, Len(ad) - a1):
                a22 = InStr(ddi, " - ")
                If a22 > 0 Then
                    dd1 = DateValue(Left(ddi, a22 - 1))
                    dd2 = DateValue(Mid(ddi, a22 + 3, 15))
                Else
                    dd1 = DateValue(ddi): dd2 = dd1
                End If
            Else
                a22 = InStr(ddi, " - ")
                dd1 = DateValue(Left(ad, a2 - 1))
                dd2 = DateValue(Mid(ad, a2 + 3, 15))
                ad = ""
            End If
        End If
        l = l + 1
        tip = "dop"
        If l = 1 Then tip = "Тек"

        nom = Left(info.Cells(i, ss10 + 1).Value, 1)
        If Not (nom = "L" Or nom = "U") Then nom = Left(info.Cells(i, ss10 + 2).Value, 1)
        Select Case nom
        Case Is = "L"
            Call Datyk(dats(), dd1, dd2, tip, 1)
            pf1 = "[Time].[Calendar].[Date]" 'Cube1
        Case Is = "U"
            Call Datyk(dats(), dd1, dd2, tip, 2)
            pf1 = "[dct_accept].[ymd].[date]" 'Cube2 (приходы)
        Case Is <> "L", "U"
            Call Datyk(dats(), dd1, dd2, tip)
            pf1 = "[dct].[ymd].[date]" 'Main cube
        End Select

        GoTo узерь
завершение:

        ThisWorkbook.Worksheets(info.Cells(i, ss10).Value).PivotTables(info.Cells(i, ss10 + 1).Value).PivotFields(pf1).VisibleItemsList = Array(dats())
    Next i
End Sub

Sub Datyk(ByRef Daty(), day1, day2, Optional tyo = "Тек", Optional Kyb = 0)
    If Not (tyo = "ГодТ") Then
        If tyo = "Тек" Then
        ElseIf tyo = "год" Then
            day1 = DateAdd("y", -1, day1): day2 = DateAdd("y", -1, day1)
        End If
        n = day2 - day1 + 1
        If Not (tyo = "dop") Then
            ReDim Daty(1 To n)
            For i = 1 To n
                Select Case Kyb
                Case Is = 0
                    Daty(i) = "[dct].[ymd].[date].&[" & Format(DateAdd("d", -i + 1, day2), "YYYYMMDD") & "]"
                Case Is = 1
                    Daty(i) = "[Time].[Calendar].[Date].&[" & Format(DateAdd("d", -i + 1, day2), "yyyy-mm-ddThh:nn:ss") & "]"
                Case Is = 2
                    Daty(i) = "[dct_accept].[ymd].[date].&[" & Format(DateAdd("d", -i + 1, day2), "YYYYMMDD") & "]"
                End Select
            Next i
        Else
            n10 = UBound(Daty)
            ReDim Preserve Daty(1 To n + n10)
            For i = 1 To n
                Select Case Kyb
                Case Is = 0
                    Daty(i + n10) = "[dct].[ymd].[date].&[" & Format(DateAdd("d", -i + 1, day2), "YYYYMMDD") & "]"
                Case Is = 1
                    Daty(i + n10) = "[Time].[Calendar].[Date].&[" & Format(DateAdd("d", -i + 1, day2), "yyyy-mm-ddThh:nn:ss") & "]"
                Case Is = 2
                    Daty(i + n10) = "[dct_accept].[ymd].[date].&[" & Format(DateAdd("d", -i + 1, day2), "YYYYMMDD") & "]"
                End Select
            Next i
        End If
    Else
        n = (day2 - day1 + 1) * 2: n1 = (day2 - day1 + 1): ReDim Daty(1 To n)
        For i = 1 To n1
            Daty(i) = "[dct].[ymd].[date].&[" & Format(DateAdd("d", -i + 1, day2), "YYYYMMDD") & "]"
            Daty(i + n1) = "[dct].[ymd].[date].&[" & Format(DateAdd("d", i - 1, DateAdd("m", -12, day1)), "YYYYMMDD") & "]"
        Next i
    End If
End Sub

Sub Сохр(Optional kniga = "Нет")
    If kniga = "Нет" Then kniga = ThisWorkbook.Name
    A = Application.DisplayAlerts: Application.DisplayAlerts = False
    Workbooks(kniga).Save
    Application.DisplayAlerts = A
End Sub

Sub Формирование_отчета_квоты()
    Dim arrSheets As Variant
    arrSheets = Array("Свод", "Details_Level3", "Details_SKU")
    ThisWorkbook.Sheets(arrSheets).Copy
    Sheets(Array("Свод", "Details_Level3", "Details_SKU")).Select
End Sub

Sub Формирование_отчета_квоты_расхождения()
    Dim arrSheets As Variant
    arrSheets = Array("Discrepancies")
    ThisWorkbook.Sheets(arrSheets).Copy
    Sheets(Array("Discrepancies")).Select
End Sub

Sub Копирка(Optional st = 0)
    Application.Calculation = xlCalculationManual
    A = Application.DisplayAlerts: Application.DisplayAlerts = False
    If st = 0 Then
        Cells.Copy: Cells(1, 1).PasteSpecial Paste:=xlPasteValues, Operation:=xlNone, SkipBlanks:=False, Transpose:=False
        Application.CutCopyMode = False
    ElseIf st = -1 Then
        Cells.Copy
    ElseIf st = 1 Then
        Cells(1, 1).PasteSpecial Paste:=xlPasteValues, Operation:=xlNone, SkipBlanks:=False, Transpose:=False
        Application.CutCopyMode = False
    End If
    Application.DisplayAlerts = A
    Application.Calculation = xlCalculationAutomatic
End Sub

Sub СохрКак(putty As String, Optional parol = "", Optional otk As Boolean = False)
    A = Application.DisplayAlerts: Application.DisplayAlerts = False: brt = 51

    If Right(putty, 3) = "pdf" Then
        ActiveSheet.ExportAsFixedFormat Type:=xlTypePDF, fileName:=putty, Quality:=xlQualityStandard, IncludeDocProperties:=True, IgnorePrintAreas:=False, OpenAfterPublish:=otk
    ElseIf Right(putty, 3) = "csv" Then
        ActiveWorkbook.SaveAs fileName:=putty, FileFormat:=xlCSV, CreateBackup:=False
    ElseIf Right(putty, 3) = "txt" Then
        ActiveWorkbook.SaveAs fileName:=putty, FileFormat:=xlText, CreateBackup:=False
    Else
        If Right(putty, 1) = "m" Then brt = 52
        ActiveWorkbook.SaveAs putty, brt, , parol
    End If
    Application.DisplayAlerts = A
End Sub

Sub Закр(Optional kniga = "Нет")
    If kniga = "Нет" Then kniga = ActiveWorkbook.Name
    A = Application.DisplayAlerts: Application.DisplayAlerts = False
    Workbooks(kniga).Close
    Application.DisplayAlerts = A
End Sub