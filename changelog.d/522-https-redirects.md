### Fixed

- On an https workspace, opening an object entry's display page by its id (`/web/<site>/c_<object>/<id>`) redirected a signed-in user to an http address that LDM does not serve. The scaffold now makes Liferay's Tomcat take https from LDM's proxy (a `RemoteIpValve` in `files/tomcat/conf/Catalina/localhost/ROOT.xml`), and the preflight reports a workspace without it. Run `/lda:resume` and restart Liferay to apply it to an existing workspace.
