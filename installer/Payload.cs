using System;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Collections.Generic;

internal static class Payload {
    const string Digest="3c3d07839fc70a56fd3dc614f61f4d97e0d4aadab67ad7d76690d8234e81686e";
    const string Url="https://apkit.danielpro.dev/downloads/APKit-windows-x64.zip";
    static string Hash(Stream input) {
        using(var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(input)).Replace("-","").ToLowerInvariant();
    }
    static void CheckParent(string path) {
        for(var p=new DirectoryInfo(path);p!=null;p=p.Parent)
            if(p.Exists && (p.Attributes & FileAttributes.ReparsePoint)!=0)
                throw new IOException("Unsupported redirected path");
    }
    static void Unpack(string root, Stream file, bool remove) {
        if(Hash(file)!=Digest) throw new InvalidDataException("Checksum");
        file.Position=0;
        using(var zip=new ZipArchive(file,ZipArchiveMode.Read,true)) {
            var files=new Dictionary<string,ZipArchiveEntry>(StringComparer.OrdinalIgnoreCase);
            var dirs=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach(var e in zip.Entries) {
                var key=e.FullName.Replace('/','\\');
                if(e.Name=="" || key.EndsWith("\\")) continue;
                string target=Path.GetFullPath(Path.Combine(root,key));
                if(key.Contains(":") || key.Contains("..") || Path.IsPathRooted(key) ||
                   !target.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException();
                files.Add(key,e);
            }
            foreach(string key in new[]{@"APKit.exe",@"APKit.ico",@"scrcpy\adb.exe",@"scrcpy\scrcpy.exe",@"scrcpy\scrcpy-server",@"scrcpy\LICENSE.txt",@"NOTICE",@"THIRD-PARTY-NOTICES.md",@"LICENSES\scrcpy-LICENSE-Apache-2.0.txt"})
                if(!files.ContainsKey(key)) throw new InvalidDataException(key);
            foreach(var row in files) {
                var target=Path.Combine(root,row.Key);
                var parent=Path.GetDirectoryName(target);
                CheckParent(parent);
                for(var dir=parent;dir!=root;dir=Path.GetDirectoryName(dir)) dirs.Add(dir);
                if(remove) {
                    if(!File.Exists(target) || (File.GetAttributes(target)&FileAttributes.ReparsePoint)!=0) continue;
                    bool original;
                    using(var source=row.Value.Open())
                    using(var stored=File.OpenRead(target)) original=Hash(source)==Hash(stored);
                    if(original) File.Delete(target);
                } else {
                    Directory.CreateDirectory(parent);
                    row.Value.ExtractToFile(target,false);
                }
            }
            if(remove) {
                var sorted=new List<string>(dirs);
                sorted.Sort((x,y)=>y.Length.CompareTo(x.Length));
                foreach(var dir in sorted) if(Directory.Exists(dir) && Directory.GetFileSystemEntries(dir).Length==0) Directory.Delete(dir);
            }
        }
    }
    internal static int Run(string[] args) {
        if(args.Length<2) return 1;
        try {
            string root=Path.GetFullPath(args[1]).TrimEnd('\\');
            CheckParent(root);
            string archive=Path.Combine(root,"APKit-0.2.6.zip");
            if(args[0]=="remove") {
                using(var f=File.OpenRead(archive)) Unpack(root,f,true);
                File.Delete(archive);
                return 0;
            }
            if(args[0]!="install" || args.Length!=3 || Directory.Exists(root) || File.Exists(root)) return 2;
            string stage=root+"-"+Guid.NewGuid().ToString("N");
            Directory.CreateDirectory(stage);
            archive=Path.Combine(stage,"APKit-0.2.6.zip");
            try {
                var local=Path.Combine(args[2],"APKit-windows-x64.zip");
                if(File.Exists(local)) File.Copy(local,archive,false);
                else {
                    ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
                    using(var web=new WebClient()) web.DownloadFile(Url,archive);
                }
                using(var f=File.OpenRead(archive)) Unpack(stage,f,false);
                Directory.Move(stage,root);
                return 0;
            } catch {
                if(File.Exists(archive)) File.Delete(archive);
                if(Directory.Exists(stage) && Directory.GetFileSystemEntries(stage).Length==0) Directory.Delete(stage);
                throw;
            }
        } catch(InvalidDataException){return 3;}catch(WebException){return 4;}catch(Exception){return 5;}
    }
}