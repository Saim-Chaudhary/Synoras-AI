// cytoscape-fcose ships no types. It is a Cytoscape extension: pass it to cytoscape.use().
declare module "cytoscape-fcose" {
  import type { Ext } from "cytoscape";
  const fcose: Ext;
  export default fcose;
}
