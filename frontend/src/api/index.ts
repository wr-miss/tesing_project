import { http } from './http'
import type {
  Project,
  Requirement,
  RequirementTree,
  FieldDef,
  Attachment,
  AuditLog,
  ExportPreview,
  ImportCommitResult,
  ImportPreview,
  ImportSheetInfo,
  MultiImportPreview,
  MultiImportCommitResult,
  CaseValues,
  CaseListItem,
  PageResult,
  RecycleItem,
  ProjectNav,
  TestRun,
  RunDetail,
  RunDiff,
  RunStats,
  Environment,
  VersionBrief,
} from '../types'

/**
 * 附件的浏览器可访问地址。http 实例的 baseURL 是 '/api'，但 <img src> 不走 axios，
 * 需要自己带上前缀（由 vite 代理转发到后端 /attachments/{id}/file）。
 */
export const attachmentFileUrl = (id: number) => `/api/attachments/${id}/file`

type CaseListParams = {
  q?: string
  page?: number
  pageSize?: number
  sortBy?: 'code' | 'updated_at' | 'created_at'
  sortOrder?: 'asc' | 'desc'
  filterFieldId?: number
  filterValues?: string[]
}

export type ProjectRole = 'view' | 'edit' | 'manage'

export type PermissionDef = { key: string; label: string; description: string }

export type ProjectPermissionGroup = {
  id: number
  name: string
  isSystem: boolean
  permissions: string[]
  memberCount: number
}

export type AuthUser = { id: number; login: string; displayName: string }

export type ProjectWithRole = Project & { role?: ProjectRole; permissions?: string[] }

export const api = {
  authRegister: (login: string, password: string, displayName?: string) =>
    http
      .post<{ accessToken: string; user: AuthUser }>('/auth/register', {
        login,
        password,
        displayName,
      })
      .then((r) => r.data),
  authLogin: (login: string, password: string) =>
    http.post<{ accessToken: string; user: AuthUser }>('/auth/login', { login, password }).then((r) => r.data),
  authMe: () => http.get<AuthUser>('/auth/me').then((r) => r.data),
  authPatchMe: (displayName: string) =>
    http.patch<AuthUser>('/auth/me', { displayName }).then((r) => r.data),

  listProjects: () => http.get<ProjectWithRole[]>('/projects').then((r) => r.data),
  getMyProjectRole: (projectId: number) =>
    http.get<{ role: ProjectRole }>(`/projects/${projectId}/my-role`).then((r) => r.data),
  permissionCatalog: () => http.get<PermissionDef[]>('/permissions/catalog').then((r) => r.data),
  listPermissionGroups: (projectId: number) =>
    http.get<ProjectPermissionGroup[]>(`/projects/${projectId}/permission-groups`).then((r) => r.data),
  createPermissionGroup: (projectId: number, name: string) =>
    http.post<ProjectPermissionGroup>(`/projects/${projectId}/permission-groups`, { name }).then((r) => r.data),
  setPermissionGroupPermissions: (projectId: number, groupId: number, permissions: string[]) =>
    http
      .put(`/projects/${projectId}/permission-groups/${groupId}/permissions`, { permissions })
      .then((r) => r.data),
  deletePermissionGroup: (projectId: number, groupId: number) =>
    http.delete(`/projects/${projectId}/permission-groups/${groupId}`).then((r) => r.data),
  listProjectMembers: (projectId: number) =>
    http
      .get<
        Array<{
          userId: number
          login: string
          displayName: string
          groupIds: number[]
          groupNames: string[]
          role?: ProjectRole
        }>
      >(`/projects/${projectId}/members`)
      .then((r) => r.data),
  upsertProjectMember: (projectId: number, login: string, groupIds: number[]) =>
    http.put(`/projects/${projectId}/members`, { login, groupIds }).then((r) => r.data),
  removeProjectMember: (projectId: number, userId: number) =>
    http.delete(`/projects/${projectId}/members/${userId}`).then((r) => r.data),
  createProject: (name: string) => http.post<Project>('/projects', { name }).then((r) => r.data),
  patchProject: (id: number, name: string) =>
    http.patch<Project>(`/projects/${id}`, { name }).then((r) => r.data),
  deleteProject: (id: number) => http.delete(`/projects/${id}`).then((r) => r.data),

  listRequirements: (projectId: number) =>
    http.get<Requirement[]>(`/projects/${projectId}/requirements`).then((r) => r.data),
  createRequirement: (projectId: number, name: string) =>
    http.post<Requirement>(`/projects/${projectId}/requirements`, { name }).then((r) => r.data),
  patchRequirement: (id: number, body: { name?: string; groupId?: number | null }) =>
    http.patch<Requirement>(`/requirements/${id}`, body).then((r) => r.data),
  deleteRequirement: (id: number) => http.delete(`/requirements/${id}`).then((r) => r.data),

  getProjectNav: (projectId: number) =>
    http.get<ProjectNav>(`/projects/${projectId}/nav`).then((r) => r.data),
  createGroup: (projectId: number, name: string, parentId?: number | null) =>
    http
      .post<{ id: number; name: string; sort: number; parentId?: number | null }>(
        `/projects/${projectId}/groups`,
        { name, parentId: parentId ?? null },
      )
      .then((r) => r.data),
  patchGroup: (id: number, body: { name?: string; sort?: number; parentId?: number | null }) =>
    http
      .patch<{ id: number; name: string; sort: number; parentId?: number | null }>(`/groups/${id}`, body)
      .then((r) => r.data),
  deleteGroup: (id: number) => http.delete(`/groups/${id}`).then((r) => r.data),

  duplicateRequirement: (id: number) =>
    http.post<Requirement>(`/requirements/${id}/duplicate`).then((r) => r.data),
  duplicateProject: (id: number) =>
    http.post<Project>(`/projects/${id}/duplicate`).then((r) => r.data),

  getTree: (requirementId: number) =>
    http.get<RequirementTree>(`/requirements/${requirementId}/tree`).then((r) => r.data),
  getProjectTree: (projectId: number) =>
    http.get<RequirementTree>(`/projects/${projectId}/tree`).then((r) => r.data),
  listCases: (requirementId: number, params: CaseListParams) =>
    http
      .get<PageResult<CaseListItem>>(`/requirements/${requirementId}/cases`, {
        params,
        paramsSerializer: {
          indexes: null, // filterValues=a&filterValues=b for FastAPI list
        },
      })
      .then((r) => r.data),
  listProjectCases: (projectId: number, params: CaseListParams) =>
    http
      .get<PageResult<CaseListItem>>(`/projects/${projectId}/cases`, {
        params,
        paramsSerializer: {
          indexes: null,
        },
      })
      .then((r) => r.data),
  createScene: (requirementId: number, name: string) =>
    http.post(`/requirements/${requirementId}/scenes`, { name }).then((r) => r.data),
  patchScene: (id: number, name: string) =>
    http.patch(`/scenes/${id}`, { name }).then((r) => r.data),
  deleteScene: (id: number) => http.delete(`/scenes/${id}`).then((r) => r.data),
  createCheckpoint: (sceneId: number, name: string) =>
    http.post(`/scenes/${sceneId}/checkpoints`, { name }).then((r) => r.data),
  patchCheckpoint: (id: number, name: string) =>
    http.patch(`/checkpoints/${id}`, { name }).then((r) => r.data),
  deleteCheckpoint: (id: number) => http.delete(`/checkpoints/${id}`).then((r) => r.data),
  createCase: (checkpointId: number, name: string) =>
    http.post(`/checkpoints/${checkpointId}/cases`, { name }).then((r) => r.data),
  patchCase: (id: number, name: string) =>
    http.patch(`/cases/${id}`, { name }).then((r) => r.data),
  deleteCase: (id: number) => http.delete(`/cases/${id}`).then((r) => r.data),
  duplicateCase: (caseId: number) => http.post(`/cases/${caseId}/duplicate`).then((r) => r.data),
  getCaseValues: (caseId: number) =>
    http.get<CaseValues[]>(`/nodes/case/${caseId}/values`).then((r) => r.data),
  putCaseValues: (caseId: number, values: CaseValues[]) =>
    http.put(`/nodes/case/${caseId}/values`, values).then((r) => r.data),
  getNodeValues: (entityType: 'scene' | 'checkpoint' | 'case', id: number) =>
    http.get<CaseValues[]>(`/nodes/${entityType}/${id}/values`).then((r) => r.data),
  putNodeValues: (
    entityType: 'scene' | 'checkpoint' | 'case',
    id: number,
    values: CaseValues[],
  ) => http.put(`/nodes/${entityType}/${id}/values`, values).then((r) => r.data),

  getColumnSettings: () =>
    http.get<{ fields: FieldDef[] }>('/column-settings').then((r) => r.data),
  patchColumnSettings: (body: {
    order?: { id: number; sort: number }[]
    hidden?: { id: number; hidden: boolean }[]
    options?: { id: number; options: unknown[] | null }[]
  }) => http.patch<{ fields: FieldDef[] }>('/column-settings', body).then((r) => r.data),

  // ---- 截图附件（备注 / 测试数据）----
  // 表格一次取回本页所有用例的附件，避免逐格请求
  queryAttachments: (body: {
    entityType: 'scene' | 'checkpoint' | 'case'
    entityIds: number[]
    fieldKeys?: string[]
  }) => http.post<Attachment[]>('/attachments/query', body).then((r) => r.data),
  uploadAttachment: (
    entityType: 'scene' | 'checkpoint' | 'case',
    entityId: number,
    fieldId: number,
    file: File,
  ) => {
    const fd = new FormData()
    fd.append('file', file)
    return http
      .post<Attachment>(`/attachments/${entityType}/${entityId}/${fieldId}`, fd)
      .then((r) => r.data)
  },
  deleteAttachment: (id: number) =>
    http.delete<{ ok: boolean }>(`/attachments/${id}`).then((r) => r.data),

  listAudits: (params: {
    entityType?: string
    entityId?: number
    requirementId?: number
    projectId?: number
    page?: number
    pageSize?: number
  }) => http.get<PageResult<AuditLog>>('/audits', { params }).then((r) => r.data),
  clearAudits: (range: 'week' | 'month' | 'quarter' | 'all') =>
    http.delete<{ deleted: number }>('/audits', { params: { range } }).then((r) => r.data),

  previewExport: (body: {
    requirementId?: number
    projectId?: number
    requirementIds?: number[]
    sceneIds?: number[]
    checkpointIds?: number[]
    caseIds?: number[]
  }) => http.post<ExportPreview>('/exports/preview', body).then((r) => r.data),
  downloadExcel: async (body: {
    requirementId?: number
    projectId?: number
    requirementIds?: number[]
    sceneIds?: number[]
    checkpointIds?: number[]
    caseIds?: number[]
  }) => {
    const res = await http.post('/exports/excel', body, { responseType: 'blob' })
    return res.data as Blob
  },
  downloadImportTemplate: async (requirementId: number) => {
    const res = await http.get(`/requirements/${requirementId}/imports/template`, {
      responseType: 'blob',
    })
    return res.data as Blob
  },
  previewImport: async (requirementId: number, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    const res = await http.post<ImportPreview>(
      `/requirements/${requirementId}/imports/preview`,
      fd,
    )
    return res.data
  },
  commitImport: async (
    requirementId: number,
    file: File,
    opts: { overwriteMode: 'none' | 'all' | 'selected'; overwriteCaseIds?: number[] },
  ) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('overwriteMode', opts.overwriteMode)
    fd.append('overwriteCaseIds', JSON.stringify(opts.overwriteCaseIds ?? []))
    const res = await http.post<ImportCommitResult>(
      `/requirements/${requirementId}/imports/commit`,
      fd,
    )
    return res.data
  },
  inspectProjectImport: async (projectId: number, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    const res = await http.post<{ sheets: ImportSheetInfo[] }>(
      `/projects/${projectId}/imports/inspect`,
      fd,
    )
    return res.data
  },
  previewProjectMultiImport: async (
    projectId: number,
    file: File,
    opts: { sheetNames: string[]; groupId?: number | null; newGroupName?: string },
  ) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('sheetNames', JSON.stringify(opts.sheetNames))
    if (opts.groupId != null) fd.append('groupId', String(opts.groupId))
    if (opts.newGroupName) fd.append('newGroupName', opts.newGroupName)
    const res = await http.post<MultiImportPreview>(`/projects/${projectId}/imports/preview`, fd)
    return res.data
  },
  commitProjectMultiImport: async (
    projectId: number,
    file: File,
    opts: {
      sheetNames: string[]
      groupId?: number | null
      newGroupName?: string
      overwriteMode?: 'none' | 'all' | 'selected'
      overwriteCaseIds?: number[]
    },
  ) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('sheetNames', JSON.stringify(opts.sheetNames))
    if (opts.groupId != null) fd.append('groupId', String(opts.groupId))
    if (opts.newGroupName) fd.append('newGroupName', opts.newGroupName)
    fd.append('overwriteMode', opts.overwriteMode ?? 'none')
    fd.append('overwriteCaseIds', JSON.stringify(opts.overwriteCaseIds ?? []))
    const res = await http.post<MultiImportCommitResult>(
      `/projects/${projectId}/imports/commit`,
      fd,
    )
    return res.data
  },

  duplicateScene: (id: number) => http.post(`/scenes/${id}/duplicate`).then((r) => r.data),
  duplicateCheckpoint: (id: number) => http.post(`/checkpoints/${id}/duplicate`).then((r) => r.data),
  batchDeleteCases: (caseIds: number[]) =>
    http.post('/cases/batch-delete', { caseIds }).then((r) => r.data),
  batchUpdateCaseValues: (body: { caseIds: number[]; fieldId: number; value: unknown }) =>
    http
      .put<{ ok: boolean; updated: number; skipped: number }>('/cases/batch-values', body)
      .then((r) => r.data),
  orderScenes: (requirementId: number, body: { id: number; sort: number }[]) =>
    http.put(`/requirements/${requirementId}/scenes/order`, body).then((r) => r.data),
  orderCheckpoints: (sceneId: number, body: { id: number; sort: number; sceneId?: number }[]) =>
    http.put(`/scenes/${sceneId}/checkpoints/order`, body).then((r) => r.data),
  orderCases: (
    checkpointId: number,
    body: { id: number; sort: number; checkpointId?: number }[],
  ) => http.put(`/checkpoints/${checkpointId}/cases/order`, body).then((r) => r.data),

  batchRecycle: (body: { sceneIds?: number[]; checkpointIds?: number[]; caseIds?: number[] }) =>
    http.post<{ ok: boolean; trees?: Record<string, RequirementTree> }>('/tree/batch-recycle', body).then(r => r.data),
  listRecycle: (params?: { entityType?: string; page?: number; pageSize?: number }) =>
    http.get<PageResult<RecycleItem>>('/recycle', { params }).then((r) => r.data),
  restoreRecycleItem: (entityType: string, id: number) =>
    http.post(`/recycle/${entityType}/${id}/restore`).then((r) => r.data),
  purgeRecycleItem: (entityType: string, id: number) =>
    http.delete(`/recycle/${entityType}/${id}`).then((r) => r.data),
  restoreRecycleBatch: (items: { entityType: string; id: number }[]) =>
    http.post('/recycle/restore', { items }).then((r) => r.data),
  purgeRecycleBatch: (items: { entityType: string; id: number }[]) =>
    http.post('/recycle/purge', { items }).then((r) => r.data),

  // ---- 执行层：批次 / 台账 ----
  listRuns: (
    projectId: number,
    params?: {
      requirementId?: number
      versionId?: number
      environmentId?: number
      status?: 'running' | 'done'
    },
  ) => http.get<TestRun[]>(`/projects/${projectId}/runs`, { params }).then((r) => r.data),
  getRun: (runId: number) => http.get<RunDetail>(`/runs/${runId}`).then((r) => r.data),
  createRun: (
    requirementId: number,
    body: {
      versionId?: number
      versionName?: string
      environmentId?: number
      environmentName?: string
      environmentType?: string
      owner?: string
      platforms?: string[]
      note?: string
      title?: string
      caseIds?: number[]
    },
  ) => http.post<RunDetail>(`/requirements/${requirementId}/runs`, body).then((r) => r.data),
  patchRun: (runId: number, body: { title?: string; owner?: string; note?: string; platforms?: string[] }) =>
    http.patch<RunDetail>(`/runs/${runId}`, body).then((r) => r.data),
  deleteRun: (runId: number) => http.delete(`/runs/${runId}`).then((r) => r.data),
  putRunItem: (
    runId: number,
    caseId: number,
    body: { result?: string | null; remark?: string | null },
  ) => http.put<RunDetail>(`/runs/${runId}/items/${caseId}`, body).then((r) => r.data),
  addRunItems: (runId: number, caseIds: number[]) =>
    http
      .post<RunDetail & { ok: boolean; added: number }>(`/runs/${runId}/items`, { caseIds })
      .then((r) => r.data),
  finishRun: (runId: number) => http.post<RunDetail>(`/runs/${runId}/finish`).then((r) => r.data),
  reopenRun: (runId: number) => http.post<RunDetail>(`/runs/${runId}/reopen`).then((r) => r.data),
  getRunDiff: (runId: number, caseId: number) =>
    http.get<RunDiff>(`/runs/${runId}/diff/${caseId}`).then((r) => r.data),
  getRunStats: (projectId: number) =>
    http.get<RunStats>(`/projects/${projectId}/runs/stats`).then((r) => r.data),

  // ---- 版本 / 环境 ----
  listVersions: (requirementId: number) =>
    http.get<VersionBrief[]>(`/requirements/${requirementId}/versions`).then((r) => r.data),
  createVersion: (requirementId: number, name: string) =>
    http.post<VersionBrief>(`/requirements/${requirementId}/versions`, { name }).then((r) => r.data),
  patchVersion: (id: number, name: string) =>
    http.patch<VersionBrief>(`/versions/${id}`, { name }).then((r) => r.data),
  deleteVersion: (id: number) => http.delete(`/versions/${id}`).then((r) => r.data),
  listEnvironments: (projectId: number) =>
    http.get<Environment[]>(`/projects/${projectId}/environments`).then((r) => r.data),
  createEnvironment: (
    projectId: number,
    body: { name: string; type?: string; baseUrl?: string },
  ) => http.post<Environment>(`/projects/${projectId}/environments`, body).then((r) => r.data),
  patchEnvironment: (
    id: number,
    body: { name?: string; type?: string; baseUrl?: string },
  ) => http.patch<Environment>(`/environments/${id}`, body).then((r) => r.data),
  deleteEnvironment: (id: number) => http.delete(`/environments/${id}`).then((r) => r.data),
}
