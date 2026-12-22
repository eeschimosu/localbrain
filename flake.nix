{
  description = "LocalBrain — Local-first, git-synced AI memory appliance (SQLite FTS5 + ONNX + MCP)";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "aarch64-darwin" "x86_64-darwin" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAllSystems (pkgs:
        let
          localbrain = pkgs.python313Packages.buildPythonApplication {
            pname = "localbrain";
            version = "0.1.0";
            pyproject = true;
            src = ./packages/engine;
            build-system = [ pkgs.python313Packages.setuptools ];
            propagatedBuildInputs = [ ];
            makeWrapperArgs = [
              "--prefix" "PATH" ":" (pkgs.lib.makeBinPath [ pkgs.git pkgs.gitleaks ])
            ];
            doCheck = false;
            meta = with pkgs.lib; {
              description = "Local-first, git-synced AI memory appliance (SQLite FTS5 + ONNX + MCP)";
              license = licenses.mit;
              mainProgram = "localbrain";
            };
          };
        in
        {
          default = localbrain;
          localbrain = localbrain;
        }
      );

      apps = forAllSystems (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.system}.default}/bin/localbrain";
        };
      });
    };
}
