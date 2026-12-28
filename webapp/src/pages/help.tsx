import { BookOpen, ExternalLink, Globe, HelpCircle, Info, Link2, Settings } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";

type HelpTab = "setup" | "build" | "api" | "links";

/** Deep links: /help#get-overte, /help#world-building. */
const HASH_TABS: Record<string, HelpTab> = {
  "#get-overte": "setup",
  "#world-building": "build",
};

export function HelpPage() {
  const { hash } = useLocation();
  const [activeTab, setActiveTab] = useState<HelpTab>(HASH_TABS[hash] ?? "setup");

  // Follow the hash on in-app navigation (the initial value covers a direct load).
  useEffect(() => {
    const tab = HASH_TABS[hash];
    if (!tab) return;
    setActiveTab(tab);
    // Wait a frame so the tab content has rendered before scrolling to the anchor.
    const t = window.setTimeout(() => {
      document.getElementById(hash.slice(1))?.scrollIntoView({ block: "start" });
    }, 0);
    return () => window.clearTimeout(t);
  }, [hash]);

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Header */}
      <div
        style={{ borderBottom: "1px solid var(--border-color)", paddingBottom: "16px" }}
        className="flex items-center gap-4"
      >
        <div className="glass-panel" style={{ padding: "12px", borderRadius: "12px" }}>
          <HelpCircle className="w-6 h-6 text-amber-500" />
        </div>
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
            Overte Help Hub
          </h2>
          <p className="text-sm text-slate-300">
            Reference guides, JS API cheat-sheets, and community links
          </p>
        </div>
      </div>

      {/* Horizontal Tabs */}
      <div className="flex border-b border-white/[0.05] gap-4">
        <button
          onClick={() => setActiveTab("setup")}
          style={{
            background: "none",
            border: "none",
            outline: "none",
            color: activeTab === "setup" ? "var(--accent-amber)" : "var(--text-secondary)",
            borderBottom:
              activeTab === "setup" ? "2px solid var(--accent-amber)" : "2px solid transparent",
            paddingBottom: "8px",
            fontSize: "14px",
            cursor: "pointer",
          }}
          className="font-bold tracking-wider uppercase transition-all"
        >
          Domain Setup
        </button>
        <button
          onClick={() => setActiveTab("build")}
          style={{
            background: "none",
            border: "none",
            outline: "none",
            color: activeTab === "build" ? "var(--accent-amber)" : "var(--text-secondary)",
            borderBottom:
              activeTab === "build" ? "2px solid var(--accent-amber)" : "2px solid transparent",
            paddingBottom: "8px",
            fontSize: "14px",
            cursor: "pointer",
          }}
          className="font-bold tracking-wider uppercase transition-all"
        >
          World Building
        </button>
        <button
          onClick={() => setActiveTab("api")}
          style={{
            background: "none",
            border: "none",
            outline: "none",
            color: activeTab === "api" ? "var(--accent-amber)" : "var(--text-secondary)",
            borderBottom:
              activeTab === "api" ? "2px solid var(--accent-amber)" : "2px solid transparent",
            paddingBottom: "8px",
            fontSize: "14px",
            cursor: "pointer",
          }}
          className="font-bold tracking-wider uppercase transition-all"
        >
          JS Scripting API
        </button>
        <button
          onClick={() => setActiveTab("links")}
          style={{
            background: "none",
            border: "none",
            outline: "none",
            color: activeTab === "links" ? "var(--accent-amber)" : "var(--text-secondary)",
            borderBottom:
              activeTab === "links" ? "2px solid var(--accent-amber)" : "2px solid transparent",
            paddingBottom: "8px",
            fontSize: "14px",
            cursor: "pointer",
          }}
          className="font-bold tracking-wider uppercase transition-all"
        >
          Useful Links
        </button>
      </div>

      {/* Tab Contents */}
      <div className="mt-6 text-sm text-slate-300 leading-relaxed">
        {activeTab === "setup" && (
          <div className="space-y-6">
            <div id="get-overte" className="glass-panel space-y-4">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <Globe className="w-4 h-4 text-sky-400" />
                <h4 className="font-bold uppercase tracking-wider text-white">Get Overte</h4>
              </div>
              <p>
                overte-mcp does not bundle Overte. Install it first. This project is verified
                against <strong>Overte 2026.10.1</strong>, the latest upstream release when this
                page was written (2026-12-20).
              </p>
              <ol className="list-decimal pl-5 space-y-2">
                <li>
                  Download the server components from{" "}
                  <a
                    href="https://overte.org/"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-amber-500 underline"
                  >
                    overte.org
                  </a>{" "}
                  or the{" "}
                  <a
                    href="https://github.com/overte-org/overte/releases"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-amber-500 underline"
                  >
                    GitHub releases page
                  </a>
                  . You need <code>domain-server</code> and <code>assignment-client</code>. The
                  Interface client is optional; it is only for walking around the world.
                </li>
                <li>
                  Start <code>domain-server</code>, then <code>assignment-client -n 9</code>. The
                  admin panel answers at <code>http://localhost:40100</code>.
                </li>
                <li>
                  Back on the Dashboard, the first-run checklist turns green as the domain answers.
                  Click <strong>Install bridge</strong>, wait for the domain to restart, and the
                  bridge connects without a GUI.
                </li>
              </ol>
            </div>

            <div className="glass-panel space-y-4">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <Settings className="w-4 h-4 text-amber-500" />
                <h4 className="font-bold uppercase tracking-wider text-white">
                  Local Sandbox Launcher
                </h4>
              </div>
              <p>
                The primary deployment method for development is the <strong>Local Sandbox</strong>{" "}
                server node. When you install Overte, run the <strong>Overte Server</strong>{" "}
                launcher to start a local background sandbox.
              </p>
              <ul className="list-disc pl-5 space-y-2">
                <li>
                  Admin Control Panel runs at <code>http://localhost:40100</code>.
                </li>
                <li>
                  Ensure default port mappings (40100, 40102) are not blocked by local firewalls.
                </li>
                <li>
                  Create an administrator username and password inside the control panel to
                  authenticate secure script injection requests.
                </li>
              </ul>
            </div>

            <div className="glass-panel space-y-3">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <Globe className="w-4 h-4 text-emerald-400" />
                <h4 className="font-bold uppercase tracking-wider text-white">
                  Local Sandbox vs Joining a Domain
                </h4>
              </div>
              <p>
                Overte has two ways to be in a world, and this dashboard keeps them separate on
                purpose:
              </p>
              <ul className="list-disc pl-5 space-y-2">
                <li>
                  <strong>Local sandbox</strong> — your own domain-server on this machine (the
                  default <code>localhost:40100</code> target). Free, private, and the only place
                  the dashboard&apos;s Start/Stop buttons can launch things for you.
                </li>
                <li>
                  <strong>Join a domain</strong> — point the dashboard&apos;s Watching switcher at
                  someone else&apos;s domain-server (host + admin port) to monitor it: nodes,
                  avatars, settings. In Interface you join the same way with{" "}
                  <em>Connect to Domain…</em> and the address. You can look but you only get
                  admin/scripting power if they gave you credentials.
                </li>
                <li>
                  <strong>Spawning always follows the bridge</strong> — the Watching switcher
                  changes which domain you <em>look at</em>. Entity spawn, inject, and animate act
                  through the bridge, which lives in whatever domain your assignment-client or
                  Interface joined. Watch one domain while standing in another and your spawns land
                  where you stand, not where you look.
                </li>
              </ul>
            </div>

            <div className="glass-panel space-y-3" data-testid="hosting-panel">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <Globe className="w-4 h-4 text-emerald-400" />
                <h4 className="font-bold uppercase tracking-wider text-white">
                  Host a Domain Others Can Join
                </h4>
              </div>
              <p>
                Your sandbox becomes joinable the moment another Interface can reach your
                domain-server. Nobody needs an account on <em>your</em> machine — they need their
                own Overte account plus a route to you:
              </p>
              <ul className="list-disc pl-5 space-y-2">
                <li>
                  <strong>Reachability.</strong> Same LAN usually just works. Over the internet, set
                  automatic networking to <em>Full</em> (UDP hole punch, no router changes) or
                  forward <strong>UDP 40102</strong> — the only port that must be public. Keep TCP
                  40100 (admin) to yourself.
                </li>
                <li>
                  <strong>Public.</strong> Grant <code>Connect</code> to <code>anonymous</code>{" "}
                  and/or <code>logged-in</code> (Domain Settings → Permissions). Optionally list the
                  domain in the Places app (Settings → Network/Directory services → Connect): anyone
                  can walk in.
                </li>
                <li>
                  <strong>Private (family-style, e.g. Steve).</strong> Grant <code>Connect</code> to
                  nobody by default, then add the person by name (<em>Add Specific User</em>{" "}
                  supersedes group permissions), or shake hands in-world and use the{" "}
                  <code>friends</code> group. People you don&apos;t add can&apos;t enter; a
                  username/IP/MAC/machine blocklist handles the rest.
                </li>
                <li>
                  <strong>Invite = send the address.</strong> There is no built-in friend-request
                  flow: in Interface, <em>Navigate → Copy Address to clipboard</em> and send the{" "}
                  <code>hifi://</code> link (or place name / IP). They paste it into the Places app
                  and teleport straight in. The dashboard&apos;s <em>Copy invite link</em> button
                  copies the watched domain&apos;s address for you.
                </li>
              </ul>
              <p>
                Official walkthroughs:{" "}
                <a
                  href="https://docs.overte.org/en/latest/host/invite-users.html"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-amber-500 underline"
                >
                  Bring Visitors to Your Domain
                </a>
                {" · "}
                <a
                  href="https://docs.overte.org/en/latest/host/configure-settings/permission-settings.html"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-amber-500 underline"
                >
                  Assign User Permissions
                </a>
                {" · "}
                <a
                  href="https://docs.overte.org/en/latest/host/configure-settings/network-settings.html"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-amber-500 underline"
                >
                  Network Settings
                </a>
              </p>
            </div>

            <div className="glass-panel space-y-3">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <Info className="w-4 h-4 text-indigo-400" />
                <h4 className="font-bold uppercase tracking-wider text-white">
                  Deployment Warning (Goliath Server)
                </h4>
              </div>
              <p>
                Docker Desktop daemon on the workstation server <code>Goliath</code> experiences
                runtime instability (daemon crashes).{" "}
                <strong>Do not deploy domain containers via Docker Desktop on Goliath</strong> at
                this time.
              </p>
              <p>
                A migration plan to host Overte domains inside a lightweight container manager (like
                Podman) is in progress and will be detailed in future releases.
              </p>
            </div>
          </div>
        )}

        {activeTab === "build" && (
          <div className="space-y-6">
            <div id="locations" className="glass-panel space-y-4">
              <h4 className="font-bold uppercase tracking-wider text-white">Locations</h4>
              <p>
                The <strong>Locations</strong> page (<code>/locations</code>) keeps places to hop
                into. Each is a small file in <code>.xr-library</code> in your home folder. The
                Discover tab asks Overte's directory which public places are online now; it starts
                with places rated for everyone, and most places are unrated, so choose "All" to see
                them. Agents use <code>overte_library_list</code>, <code>overte_location_save</code>{" "}
                and <code>overte_places_browse</code>.
              </p>
            </div>
            <div id="projects" className="glass-panel space-y-4">
              <h4 className="font-bold uppercase tracking-wider text-white">Projects</h4>
              <p>
                A project is a set of objects saved from the world. On the World Map choose "Select
                area", drag a rectangle, untick what should stay out (usually the ground), and save.
                The world is not changed. The <strong>Projects</strong> page (<code>/projects</code>
                ) lists, renames and deletes them; placing a copy in the world is not built yet.
                Agents use <code>overte_project_save</code>. If it asks you to restart the bridge,
                restart the assignment-client from the domain server's admin page.
              </p>
            </div>
            <div id="world-building" className="glass-panel space-y-4">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <BookOpen className="w-4 h-4 text-amber-500" />
                <h4 className="font-bold uppercase tracking-wider text-white">
                  World Map and controller
                </h4>
              </div>
              <p>
                The <strong>World Map</strong> page (<code>/map</code>) draws the live domain from
                above. It reads <code>/api/overte/nearby</code> every 3 seconds (Pause stops the
                polling). The Y slice hides entities outside a height band. Zones are drawn as
                outlines under everything else. Fit frames the solid entities and ignores zones,
                unless there are only zones, then it frames those. If the bridge goes away, the last
                drawing stays greyed out with the reason in a banner; it is never shown as an empty
                domain.
              </p>
              <p>
                Click an entity to select it. The controller panel moves it by the chosen step
                (0.05, 0.1, 0.5, 1 or 5 m). Duplicate copies it, Delete asks for confirmation. Keys
                work whenever an entity is selected and focus is not in a text field.
              </p>
              <table className="w-full text-left">
                <thead>
                  <tr className="text-white">
                    <th className="pb-2 pr-4">Key</th>
                    <th className="pb-2">Action</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="pr-4">
                      <code>W</code> / <code>S</code> or <code>Up</code> / <code>Down</code>
                    </td>
                    <td>Forward (-Z) / back (+Z)</td>
                  </tr>
                  <tr>
                    <td className="pr-4">
                      <code>A</code> / <code>D</code> or <code>Left</code> / <code>Right</code>
                    </td>
                    <td>Left (-X) / right (+X)</td>
                  </tr>
                  <tr>
                    <td className="pr-4">
                      <code>R</code> / <code>F</code>
                    </td>
                    <td>Up / down (Y)</td>
                  </tr>
                  <tr>
                    <td className="pr-4">
                      <code>Q</code> / <code>E</code>
                    </td>
                    <td>Rotate 15 degrees left / right about the vertical axis</td>
                  </tr>
                  <tr>
                    <td className="pr-4">
                      <code>Esc</code>
                    </td>
                    <td>Disarm a prop from the palette</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div className="glass-panel space-y-4">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <BookOpen className="w-4 h-4 text-emerald-400" />
                <h4 className="font-bold uppercase tracking-wider text-white">Prop catalogue</h4>
              </div>
              <p>
                The palette on the map page lists ready-made props. Arm one, then click the map to
                drop it there. Drops are permanent by default; untick Permanent and they get a
                one-hour lifetime. The same catalogue is available to agents as{" "}
                <code className="text-sky-400">overte_props_list</code> and{" "}
                <code className="text-sky-400">overte_prop_spawn</code>.
              </p>
              <ul className="list-disc pl-5 space-y-1">
                <li>
                  <strong>furniture</strong>: round-table, bench, stool, bookshelf, sofa
                </li>
                <li>
                  <strong>lighting</strong>: floor-lamp, spotlight, string-lights
                </li>
                <li>
                  <strong>signage</strong>: text-sign, web-screen, notice-board
                </li>
                <li>
                  <strong>nature</strong>: tree, bush, rock, planter
                </li>
                <li>
                  <strong>fx</strong>: particle-fountain, fire-pit, mirror
                </li>
                <li>
                  <strong>navigation</strong>: portal-arch, spawn-pad, waypoint-pillar
                </li>
                <li>
                  <strong>showcase</strong>: spinning-pedestal, display-plinth
                </li>
                <li>
                  <strong>utility</strong>: floor-tile-4m, wall-panel-4m, ramp, heartbeat-cube
                </li>
              </ul>
              <p>
                Add your own by editing <code>data/props/catalogue.json</code>. Each prop has an{" "}
                <code>id</code> (lowercase, hyphens), <code>name</code>, <code>category</code>,{" "}
                <code>description</code>, <code>recolorable</code> and a list of <code>parts</code>.
                A part has a <code>type</code>, an <code>offset</code> from the drop point,{" "}
                <code>dimensions</code>, optional <code>yaw</code>, <code>pitch</code> and{" "}
                <code>roll</code> in degrees, <code>color</code> (0 to 1 floats), extra Overte{" "}
                <code>properties</code>, and optionally <code>script</code> or{" "}
                <code>server_script</code> naming a file in the script depot. Client{" "}
                <code>script</code> URLs are served by this backend at 127.0.0.1 unless{" "}
                <code>OVERTE_BRIDGE_PUBLIC_URL</code> is set, so visitors on other machines cannot
                load them. Text parts take <code>backgroundColor</code> and <code>textColor</code>{" "}
                (0 to 255) in <code>properties</code>, never <code>color</code>. Unknown fields and
                reserved keys (position, rotation, parent and similar) are rejected. A bad prop is
                reported with its id and the rest of the catalogue still loads.
              </p>
              <p className="text-slate-400">
                Not yet verified live: some parts (ParticleEffect, Web, Light with pitch, Torus
                orientation) have only been checked against fakes. See STATUS.md.
              </p>
            </div>

            <div className="glass-panel space-y-4">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <BookOpen className="w-4 h-4 text-indigo-400" />
                <h4 className="font-bold uppercase tracking-wider text-white">
                  World-building tools (v0.3.0)
                </h4>
              </div>
              <p>
                <code className="text-sky-400">overte_zone_spawn</code> creates a Zone with a skybox
                (panorama, cube map or flat color), sun, ambient light and haze. Example: &quot;Add
                a sunset skybox zone, 100 m wide, at the origin.&quot;
              </p>
              <p>
                <code className="text-sky-400">overte_scene_import</code> builds many entities in
                one call, parents first, with ids remapped. It accepts an Overte export or a URL.
                Example: &quot;Import this scene JSON at an offset of 10 m on X.&quot;
              </p>
              <p>
                <code className="text-sky-400">overte_content_backups</code>,{" "}
                <code className="text-sky-400">overte_content_backup_create</code>,{" "}
                <code className="text-sky-400">overte_content_backup_restore</code> and{" "}
                <code className="text-sky-400">overte_content_backup_delete</code> manage the
                domain-server&apos;s own content archives. Restore replaces everything built since
                and needs <code>confirm=True</code>. Example: &quot;Back up the domain before I
                change the layout.&quot;
              </p>
              <p>
                <code className="text-sky-400">overte_domain_permissions</code> and{" "}
                <code className="text-sky-400">overte_domain_permissions_set</code> read and change
                the anonymous, friends, localhost and logged-in ranks, and confirm by reading the
                value back. Example: &quot;Let logged-in users rez entities.&quot;
              </p>
              <p>
                <code className="text-sky-400">overte_script_status</code> reports whether an
                entity&apos;s server script is running and its last error. It needs an Interface
                bridge; headless it returns <code>needs_interface_bridge</code>. Example: &quot;Why
                is the server script on that cube not running?&quot;
              </p>
              <p>
                <code className="text-sky-400">overte_fixture_spawn</code> drops test fixtures (box,
                cup, ball, table, chair) for gripper and manipulation tests. Example: &quot;Spawn a
                cup at 0, 1, -2.&quot;
              </p>
            </div>
          </div>
        )}

        {activeTab === "api" && (
          <div className="space-y-6">
            {/* Overview */}
            <div className="glass-panel space-y-4">
              <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
                <BookOpen className="w-4 h-4 text-amber-500" />
                <h4 className="font-bold uppercase tracking-wider text-white">
                  Overte Entity Scripting Guide
                </h4>
              </div>
              <p className="text-sm text-slate-300 leading-relaxed">
                Overte entity scripts are JavaScript files that run inside the Interface client.
                They control entity behaviour through lifecycle callbacks, physics events, and the{" "}
                <code className="text-sky-400">Entities</code> API. Scripts are attached by setting
                the entity's <code className="text-sky-400">script</code> property to the script
                URL.
              </p>
            </div>

            {/* Lifecycle */}
            <div className="glass-panel space-y-3">
              <h5 className="text-sm font-bold text-white flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                Lifecycle Callbacks
              </h5>
              <div className="font-mono text-sm text-sky-400 bg-black/35 p-3 rounded-xl space-y-2">
                <div>
                  <p className="text-white text-sm">this.preload = function(entityID)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Called when the script first loads. entityID is the target entity. Store it for
                    use in update().
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">this.update = function(deltaTime)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Called every frame. deltaTime is seconds since last frame. Use for animation,
                    physics, AI logic.
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">this.unload = function()</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Called when the script is removed or entity is deleted. Clean up timers and
                    listeners here.
                  </p>
                </div>
              </div>
            </div>

            {/* Events */}
            <div className="glass-panel space-y-3">
              <h5 className="text-sm font-bold text-white flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-400" />
                Interaction Events
              </h5>
              <div className="font-mono text-sm text-sky-400 bg-black/35 p-3 rounded-xl space-y-2">
                <div>
                  <p className="text-white text-sm">
                    this.clickReleaseEvent = function(entityID, event)
                  </p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Fires when a user clicks/releases on the entity. event contains mouse data.
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">this.enterEntity = function(entityID)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Fires when an avatar enters the entity's bounding box.
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">this.leaveEntity = function(entityID)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Fires when an avatar exits the entity's bounding box.
                  </p>
                </div>
              </div>
            </div>

            {/* Key API Functions */}
            <div className="glass-panel space-y-3">
              <h5 className="text-sm font-bold text-white flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                Key Entities API
              </h5>
              <div className="font-mono text-sm text-sky-400 bg-black/35 p-3 rounded-xl space-y-3">
                <div>
                  <p className="text-white text-sm">Entities.addEntity(properties)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Create a new entity. properties is an object with type, name, position,
                    dimensions, modelURL, script, etc. Returns the new entity UUID.
                  </p>
                  <p className="text-sm text-slate-300 mt-1">
                    Example: Entities.addEntity({"{"} type: "Box", name: "MyBox", position: {"{"} x:
                    0, y: 1, z: -3 {"}"} {"}"})
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">Entities.editEntity(entityID, properties)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Modify an entity's properties. Supports position, rotation, dimensions, color,
                    script, userData, etc.
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">
                    Entities.getEntityProperties(entityID, properties)
                  </p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Get current property values. Second argument is optional comma-separated
                    property string like "position,rotation".
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">Entities.deleteEntity(entityID)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Permanently remove an entity from the domain.
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">
                    Entities.setJointRotation(entityID, jointIndex, quaternion)
                  </p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Set the rotation of a skeletal joint by index. Use getJointNames() first to find
                    joint indices.
                  </p>
                </div>
                <div>
                  <p className="text-white text-sm">Entities.getJointNames(entityID)</p>
                  <p className="text-slate-300 not-italic font-sans mt-0.5">
                    Returns array of joint name strings for a model entity with an armature.
                    Requires FBX or glTF format (not VRM).
                  </p>
                </div>
              </div>
            </div>

            {/* Utilities */}
            <div className="glass-panel space-y-3">
              <h5 className="text-sm font-bold text-white flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-purple-400" />
                Utility Objects
              </h5>
              <div className="space-y-3 text-sm text-slate-300">
                <div className="bg-black/20 p-3 rounded-xl">
                  <p className="font-bold text-white mb-1">Quat</p>
                  <p className="text-sm text-slate-300">Quaternion math for rotations.</p>
                  <ul className="list-disc pl-4 mt-1 text-sm text-slate-300 space-y-0.5">
                    <li>
                      <code className="text-sky-400">Quat.fromPitchYawRollDegrees(p, y, r)</code> —
                      Create quaternion from Euler angles
                    </li>
                    <li>
                      <code className="text-sky-400">Quat.multiply(a, b)</code> — Multiply two
                      quaternions
                    </li>
                    <li>
                      <code className="text-sky-400">Quat.angle(q)</code> — Get rotation angle
                    </li>
                    <li>
                      <code className="text-sky-400">Quat.axis(q)</code> — Get rotation axis
                    </li>
                  </ul>
                </div>
                <div className="bg-black/20 p-3 rounded-xl">
                  <p className="font-bold text-white mb-1">Vec3</p>
                  <p className="text-sm text-slate-300">3D vector math.</p>
                  <ul className="list-disc pl-4 mt-1 text-sm text-slate-300 space-y-0.5">
                    <li>
                      <code className="text-sky-400">Vec3.sum(a, b)</code> — Add vectors
                    </li>
                    <li>
                      <code className="text-sky-400">Vec3.multiply(a, b)</code> — Multiply vectors
                    </li>
                    <li>
                      <code className="text-sky-400">Vec3.multiplyQbyV(q, v)</code> — Rotate vector
                      by quaternion
                    </li>
                    <li>
                      <code className="text-sky-400">Vec3.distance(a, b)</code> — Distance between
                      points
                    </li>
                  </ul>
                </div>
                <div className="bg-black/20 p-3 rounded-xl">
                  <p className="font-bold text-white mb-1">MyAvatar</p>
                  <p className="text-sm text-slate-300">Access the local user's avatar.</p>
                  <ul className="list-disc pl-4 mt-1 text-sm text-slate-300 space-y-0.5">
                    <li>
                      <code className="text-sky-400">MyAvatar.position</code> — Current position
                    </li>
                    <li>
                      <code className="text-sky-400">MyAvatar.orientation</code> — Current rotation
                      quaternion
                    </li>
                    <li>
                      <code className="text-sky-400">MyAvatar.sessionUUID</code> — Unique session ID
                    </li>
                  </ul>
                </div>
              </div>
            </div>

            {/* Script Patterns */}
            <div className="glass-panel space-y-3">
              <h5 className="text-sm font-bold text-white flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-pink-400" />
                Common Script Patterns
              </h5>
              <div className="space-y-3 text-sm">
                <div className="bg-black/20 p-3 rounded-xl">
                  <p className="font-bold text-white mb-1 text-sm">Continuous Spin</p>
                  <p className="text-sm text-slate-300 mb-2">
                    Rotates entity along Y axis each frame.
                  </p>
                  <pre className="font-mono text-[10px] text-sky-400">{`this.update = function(dt) {
  var r = Entities.getEntityProperties(
    _entityID, "rotation").rotation;
  var nr = Quat.multiply(r,
    Quat.fromPitchYawRollDegrees(0,45*dt,0));
  Entities.editEntity(_entityID, {rotation:nr});
};`}</pre>
                </div>
                <div className="bg-black/20 p-3 rounded-xl">
                  <p className="font-bold text-white mb-1 text-sm">Click to Toggle Color</p>
                  <p className="text-sm text-slate-300 mb-2">Changes colour when clicked.</p>
                  <pre className="font-mono text-[10px] text-sky-400">{`var colors = [{r:1,g:0,b:0},{r:0,g:1,b:0},{r:0,g:0,b:1}];
var idx = 0;
this.clickReleaseEvent = function(eid) {
  idx = (idx + 1) % colors.length;
  Entities.editEntity(eid, {color: colors[idx]});
};`}</pre>
                </div>
              </div>
            </div>

            {/* Related Scripts */}
            <div className="glass-panel space-y-3">
              <h5 className="text-sm font-bold text-white flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />
                Available Scripts
              </h5>
              <p className="text-sm text-slate-300">
                Open the <strong className="text-white">Scripting</strong> page and browse the
                Script Depot for pre-built scripts you can load, inspect, and inject onto entities.
              </p>
              <ul className="text-sm space-y-1 text-slate-300">
                <li>
                  <code className="text-sky-400 text-sm">spin.js</code> — Attach to any entity to
                  make it rotate
                </li>
                <li>
                  <code className="text-sky-400 text-sm">dance-script.js</code> — Skeletal animation
                  for model entities with armatures
                </li>
                <li>
                  <code className="text-sky-400 text-sm">overte-mcp-bridge.js</code> — Required
                  bridge; connect to the MCP WebSocket from Interface
                </li>
              </ul>
            </div>
          </div>
        )}

        {activeTab === "links" && (
          <div className="glass-panel space-y-5">
            <div className="flex items-center gap-2 border-b border-white/[0.05] pb-2">
              <Link2 className="w-4 h-4 text-amber-500" />
              <h4 className="font-bold uppercase tracking-wider text-white">
                Useful Links & Documentation
              </h4>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <a
                href="https://overte.org/"
                target="_blank"
                rel="noopener noreferrer"
                className="glass-card flex justify-between items-center group text-slate-300 hover:text-white"
                style={{ textDecoration: "none" }}
              >
                <div>
                  <h5 className="font-bold text-white">Overte Official Website</h5>
                  <p className="text-sm text-slate-300">Download clients and servers</p>
                </div>
                <ExternalLink className="w-4 h-4 text-slate-300 group-hover:text-amber-500 transition-colors" />
              </a>

              <a
                href="https://github.com/overte-org"
                target="_blank"
                rel="noopener noreferrer"
                className="glass-card flex justify-between items-center group text-slate-300 hover:text-white"
                style={{ textDecoration: "none" }}
              >
                <div>
                  <h5 className="font-bold text-white">Overte GitHub</h5>
                  <p className="text-sm text-slate-300">Overte organization repositories</p>
                </div>
                <ExternalLink className="w-4 h-4 text-slate-300 group-hover:text-amber-500 transition-colors" />
              </a>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
