$docPath = "c:\Users\chetana\OneDrive\Desktop\smartparkingsystem1 (1)\smartparkingsystem\report\Smart_Parking_Management_System_Report.docx"
$pdfPath = "c:\Users\chetana\OneDrive\Desktop\smartparkingsystem1 (1)\smartparkingsystem\report\Smart_Parking_Management_System_Report.pdf"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0

try {
    $doc = $word.Documents.Open($docPath)
    $doc.Repaginate()
    $totalPages = $doc.ComputeStatistics(2)

    # Locate CHAPTER 1 start offset so body searches never match TOC/LOF/LOT rows
    $ch1FindRng = $doc.Content
    $f = $ch1FindRng.Find
    $f.ClearFormatting()
    $f.Text = "CHAPTER 1"
    $f.Forward = $true
    $f.Wrap = 0
    [void]$f.Execute()
    $bodyStartPos = $ch1FindRng.Start

    function Get-BodyTextPage($searchText) {
        $rng = $doc.Range($bodyStartPos, $doc.Content.End)
        $find = $rng.Find
        $find.ClearFormatting()
        $find.Text = $searchText
        $find.MatchCase = $true
        $find.Forward = $true
        $find.Wrap = 0
        if ($find.Execute()) {
            return @($rng.Information(1), $rng.Information(3))
        }
        return $null
    }

    function Get-AnyTextPage($searchText) {
        $rng = $doc.Content
        $find = $rng.Find
        $find.ClearFormatting()
        $find.Text = $searchText
        $find.MatchCase = $true
        $find.Forward = $true
        $find.Wrap = 0
        if ($find.Execute()) {
            return @($rng.Information(1), $rng.Information(3))
        }
        return $null
    }

    $ch1 = Get-BodyTextPage "CHAPTER 1"
    $refPg = Get-BodyTextPage "[1] R. Elmasri"
    $appPg = Get-BodyTextPage "DEPARTMENT VISION, MISSION"
    $bodyPages = $totalPages - $ch1[1] + 1
    $ch1ToRefPages = $refPg[1] - $ch1[1] + 1
    Write-Host "Total Pages (including front matter): $totalPages"
    Write-Host "CHAPTER 1 starts at adjusted page $($ch1[0]) (physical page $($ch1[1]))"
    Write-Host "REFERENCES starts at adjusted page $($refPg[0]) (physical page $($refPg[1]))"
    Write-Host "Appendix starts at adjusted page $($appPg[0]) (physical page $($appPg[1]))"
    Write-Host "Body + References + Appendix pages: $bodyPages (Ch1..Ref: $ch1ToRefPages)"

    # Update front-matter abstract/LOF page numbers too
    $absPg = Get-AnyTextPage "ABSTRACT"
    $lofPg = Get-AnyTextPage "LIST OF FIGURES"

    $tocTbl = $doc.Tables.Item(6)
    for ($r = 2; $r -le $tocTbl.Rows.Count; $r++) {
        $ch = $tocTbl.Cell($r, 1).Range.Text.Trim("`r", "`a", " ")
        $title = $tocTbl.Cell($r, 2).Range.Text.Trim("`r", "`a", " ")
        if ($title -in @("Certificate","CCA Evaluation Rubrics and Marks Allotment","Declaration","Acknowledgement")) {
            continue
        }
        if ($title -eq "Abstract") {
            $tocTbl.Cell($r, 3).Range.Text = "vi"
            continue
        }
        if ($title -like "List of Figures*") {
            $tocTbl.Cell($r, 3).Range.Text = "viii"
            continue
        }
        $target = if ($ch -ne "") { "CHAPTER $ch" } elseif ($title -like "Appendix*") { "DEPARTMENT VISION, MISSION" } elseif ($title -eq "References") { "[1] R. Elmasri" } elseif ($title -like "5.6 *") { "5.6 Triggers, Stored Procedures" } elseif ($title -like "5.5 *") { "5.5 Front-end Integration" } elseif ($title -like "1.6 *") { "1.6 Relevance to Sustainable" } else { $title }
        $pg = Get-BodyTextPage $target
        if ($pg) {
            $tocTbl.Cell($r, 3).Range.Text = "$($pg[0])"
        }
    }

    $lofTbl = $doc.Tables.Item(7)
    for ($r = 2; $r -le $lofTbl.Rows.Count; $r++) {
        $fnum = $lofTbl.Cell($r, 1).Range.Text.Trim("`r", "`a", " ")
        $pg = Get-BodyTextPage "Fig. $fnum"
        if ($pg) {
            $lofTbl.Cell($r, 3).Range.Text = "$($pg[0])"
        }
    }

    $lotTbl = $doc.Tables.Item(8)
    for ($r = 2; $r -le $lotTbl.Rows.Count; $r++) {
        $tnum = $lotTbl.Cell($r, 1).Range.Text.Trim("`r", "`a", " ")
        $pg = Get-BodyTextPage "Table $tnum"
        if ($pg) {
            $lotTbl.Cell($r, 3).Range.Text = "$($pg[0])"
        }
    }

    $doc.Save()
    $doc.ExportAsFixedFormat($pdfPath, 17)
    $doc.Close()
    Write-Host "Saved DOCX and exported PDF preview successfully."
}
finally {
    $word.Quit()
    [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
}
