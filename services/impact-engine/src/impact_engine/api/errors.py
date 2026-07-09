class AnalysisNotFoundError(Exception):
    """Raised when an analysis_id from resolve-candidate/write-back doesn't
    exist in the AnalysisStore (unknown id, or a disambiguation-stage record
    with no chosen candidate yet)."""

    def __init__(self, analysis_id: str):
        super().__init__(f"no analysis found for id {analysis_id!r}")
        self.analysis_id = analysis_id
