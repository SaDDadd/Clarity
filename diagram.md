```mermaid
classDiagram
  class models {
  }
  class audit_logs {
  }
  class project {
  }
  class project_invitations {
  }
  class project_members {
  }
  class refresh_token {
  }
  class task {
  }
  class task_comments {
  }
  class task_favorites {
  }
  class user {
  }
  class schemas {
  }
  class audit_logs {
  }
  class auth {
  }
  class comment {
  }
  class common {
  }
  class invitation {
  }
  class project {
  }
  class task {
  }
  class user {
  }
  audit_logs --> common
  invitation --> common
  project --> common
  task --> common

```