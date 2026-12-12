export type ProjectRole = 'view' | 'edit' | 'manage'

export type Project = { id: number; name: string; role?: ProjectRole }
export type Requirement = { id: number; project_id: number; name: string }

export type CaseItem = {
  id: number
  name: string
  code?: string
  sort?: number
  createdAt?: string
  updatedAt?: string
  values?: CaseValues[]
}
export type CheckpointItem = {
  id: number
  name: string
  sort?: number
  createdAt?: string
  updatedAt?: string
  values?: CaseValues[]
  cases: CaseItem[]
}
export type SceneItem = {
  id: number
  code: string
  name: string
  sort?: number
  createdAt?: string
  updatedAt?: string
  values?: CaseValues[]
  checkpoints: CheckpointItem[]
  requirementId?: number
  requirementName?: string
}
export type RequirementTree = {
  requirement: { id: number; name: string }
  scenes: SceneItem[]
}

export type FieldDef = {
  id: number
  name: string
  key: string
  type: string
  options?: unknown[] | null
  sort: number
  width?: number | null
  hidden?: boolean
  deleted_at?: string | null
  template_id?: number
}

export type Template = {
  id: number
  scope: string
  requirement_id: number
  name: string
  fields: FieldDef[]
  is_active?: boolean
  refCount?: number
}

export type CaseValues = { fieldId: number; value: unknown }

export type CaseListItem = {
  id: number
  name: string
  code?: string
  sceneId: number
  sceneCode: string
  sceneName: string
  checkpointId: number
  checkpointName: string
  values: CaseValues[]
  createdAt?: string
  updatedAt?: string
  requirementId?: number
  requirementName?: string
}

export type PageResult<T> = {
  items: T[]
  total: number
  page: number
  pageSize: number
  pageCount?: number
  totalScenes?: number
  totalCases?: number
  pageSceneCount?: number
  pageCaseCount?: number
  pageSceneIds?: number[]
}

export type AuditLog = {
  id: number
  entity_type: string
  entity_id: number
  action: string
  actor?: string
  before?: unknown
  after?: unknown
  created_at?: string
}

export type ExportColumn = { key: string; name: string; type?: string }

export type ExportSheet = {
  name: string
  columns: ExportColumn[]
  rows: Record<string, unknown>[]
}

export type ExportPreview = {
  sheets: ExportSheet[]
}

export type ExportScope = {
  requirementIds?: number[]
  sceneIds?: number[]
  checkpointIds?: number[]
  caseIds?: number[]
}

export type ImportPreviewRow = {
  rowIndex: number
  status: 'create' | 'conflict' | 'error' | 'structure'
  scene: string
  checkpoint: string
  case: string
  error?: string | null
  existingCaseId?: number | null
  createScene?: boolean
  createCheckpoint?: boolean
  warnings?: string[]
}

export type ImportPreview = {
  summary: {
    createScenes: number
    createCheckpoints: number
    createCases: number
    conflicts: number
    errors: number
    totalRows: number
  }
  rows: ImportPreviewRow[]
}

export type ImportSheetInfo = {
  name: string
  ok: boolean
  error?: string | null
  dataRowCount?: number
}

export type MultiImportSheetPreview = {
  sheetName: string
  requirementName: string | null
  ok: boolean
  error?: string | null
  summary: ImportPreview['summary'] | null
  rows: ImportPreviewRow[]
}

export type MultiImportPreview = {
  sheets: MultiImportSheetPreview[]
  summary: ImportPreview['summary'] & {
    createRequirements: number
    skipSheets: number
  }
}

export type MultiImportCommitResult = {
  groupId: number | null
  createdRequirements: {
    sheetName: string
    requirementId: number
    requirementName: string
    createdScenes: number
    createdCheckpoints: number
    createdCases: number
    overwritten: number
    skipped: number
    failed: number
  }[]
  skipped: { sheetName: string; error: string }[]
}

export type ImportCommitResult = {
  createdScenes: number
  createdCheckpoints: number
  createdCases: number
  overwritten: number
  skipped: number
  failed: number
}

export type Selection = {
  projectId?: number
  requirementId?: number
  /** default `requirement` when requirementId set */
  view?: 'requirement' | 'allCases'
}

export type NavRequirement = {
  id: number
  name: string
  caseCount: number
  groupId: number | null
}

export type NavGroup = {
  id: number
  name: string
  sort: number
  /** 嵌套分组：挂在哪个父组下（null = 顶级） */
  parentId?: number | null
  requirements: NavRequirement[]
}

export type ProjectNav = {
  totalCaseCount: number
  groups: NavGroup[]
  ungrouped: NavRequirement[]
}

export type RecycleItem = {
  entityType: string
  id: number
  name: string
  code?: string | null
  deletedAt?: string | null
  projectId?: number | null
  projectName?: string | null
}

/** 单元格截图附件（备注 / 测试数据字段） */
export type Attachment = {
  id: number
  entityType: string
  entityId: number
  fieldId: number
  filename: string
  mime?: string | null
  size: number
  createdAt?: string | null
}

// ---------------------------------------------------------------------------
// 执行层：批次（TestRun）与台账（执行结果）
// ---------------------------------------------------------------------------

export type Environment = {
  id: number
  projectId?: number
  name: string
  type?: string | null
  baseUrl?: string | null
  extra?: unknown
}

export type VersionBrief = {
  id: number
  name: string
}

export type RunCounts = {
  total: number
  passed: number
  failed: number
  blocked: number
  skipped: number
  untested: number
  /** 已测 = total - untested */
  tested: number
  /** 通过率（0–100，保留一位小数）。分母只算「已测」——把未测算进去会让进度看起来像质量崩了 */
  passRate: number
}

export type TestRun = {
  id: number
  projectId: number
  requirementId: number
  requirementName?: string | null
  version?: VersionBrief | null
  environment?: Environment | null
  round: number
  title?: string | null
  owner?: string | null
  /** 执行端：这一轮在哪些端上跑，多选 */
  platforms?: string[]
  status: 'running' | 'done'
  note?: string | null
  startedAt?: string | null
  finishedAt?: string | null
  counts: RunCounts
}

export type RunSnapshot = {
  code?: string
  name?: string
  revision?: number
  fields?: Record<string, unknown>
}

export type RunItem = {
  caseId: number
  code?: string | null
  name?: string | null
  revision?: number | null
  snapshotRevision?: number | null
  /** 用例在测完之后被改过：结论仍有效，但它对应的是快照那份正文 */
  stale: boolean
  caseDeleted: boolean
  sceneId?: number | null
  sceneName?: string | null
  sceneCode?: string | null
  checkpointId?: number | null
  checkpointName?: string | null
  /** 优先级（现场取，用例已删时回退快照） */
  priority?: unknown
  result?: string | null
  remark?: string | null
  executedAt?: string | null
  snapshot?: RunSnapshot | null
  liveBody?: Record<string, unknown>
  changedFields?: string[]
}

export type RunDetail = {
  run: TestRun
  fieldLabels: Record<string, string>
  fieldOrder: string[]
  resultChoices: string[]
  items: RunItem[]
}

export type RunDiffRow = {
  key: string
  label: string
  snapshot?: unknown
  live?: unknown
  changed: boolean
}

export type RunDiff = {
  runId: number
  caseId: number
  code?: string | null
  name?: string | null
  snapshotRevision?: number | null
  liveRevision?: number | null
  caseDeleted: boolean
  rows: RunDiffRow[]
}

export type RunStatsRunItem = {
  id: number
  title?: string | null
  round: number
  owner?: string | null
  status: 'running' | 'done'
  startedAt?: string | null
  counts: RunCounts
}

export type RunStatsBucket = {
  version: string
  environment: string
  environmentType?: string | null
  runs: number
  counts: RunCounts
  /** 桶内批次明细：点击概览记录跳到对应批次详情 */
  runItems: RunStatsRunItem[]
}

export type RunStats = {
  buckets: RunStatsBucket[]
  totalRuns: number
}
